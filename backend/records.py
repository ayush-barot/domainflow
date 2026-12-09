"""Durable desired DNS configuration; publishing is an offline operator action."""
from datetime import datetime, timezone
import os
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import current_user
from db import DNSRecord, DNSRecordHistory, Domain, User, get_db
from dns import RecordRequest, SUPPORTED_TYPES, build_rrset
from workspace_events import record_user_event

router = APIRouter(prefix="/api/v1/domains", tags=["dns records"])
TYPES = set(SUPPORTED_TYPES)


class SaveRecordBody(BaseModel):
    type: Literal["A", "AAAA", "CNAME", "TXT", "MX", "CAA", "SRV"]
    value: str = Field(min_length=1, max_length=253)
    ttl: int = Field(default=300, ge=60, le=86400)
    record_id: int | None = None


class UpdateRecordBody(BaseModel):
    value: str = Field(min_length=1, max_length=253)
    ttl: int = Field(default=300, ge=60, le=86400)


def owned(db, user, domain_id, lock=False, require_active=False):
    query = select(Domain).where(Domain.id == domain_id, Domain.owner_id == user.id)
    domain = db.scalar(query.with_for_update() if lock else query)
    if not domain:
        raise HTTPException(404, "Domain not found")
    if require_active and domain.suspended:
        raise HTTPException(403, "Domain is suspended by moderation")
    return domain


def serialize(record: DNSRecord) -> dict:
    if record.sync_error:
        status = "sync_error"
    elif record.dirty:
        status = "pending"
    else:
        status = "applied_to_server"
    return {
        "id": record.id,
        "type": record.kind,
        "value": record.value,
        "ttl": record.ttl,
        "status": status,
        "deleted": record.deleted,
        "sync_error": record.sync_error,
        "last_synced_at": record.last_synced_at,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


def _record_history(
    db: Session,
    domain_id: int,
    actor_id: int,
    action: str,
    kind: str,
    value: str,
    ttl: int,
    detail: str | None = None,
) -> None:
    db.add(
        DNSRecordHistory(
            domain_id=domain_id,
            actor_id=actor_id,
            action=action,
            kind=kind,
            value=value,
            ttl=ttl,
            detail=detail[:255] if detail else None,
        )
    )


def _validate_cname_rules(rows: list[DNSRecord], target_type: str, exclude_id: int | None = None) -> None:
    others = [r for r in rows if not r.deleted and r.id != exclude_id]
    if target_type == "CNAME":
        if any(r.kind != "CNAME" for r in others):
            raise HTTPException(409, "CNAME cannot coexist with other records")
        if any(r.kind == "CNAME" for r in others):
            raise HTTPException(409, "Only one CNAME record is permitted per domain")
    elif any(r.kind == "CNAME" for r in others):
        raise HTTPException(409, "CNAME cannot coexist with other records")


def _validate_rrset(domain: Domain, kind: str, value: str, ttl: int) -> None:
    try:
        build_rrset(domain.name, os.getenv("DNS_PARENT_ZONE", "domainflow.test"), RecordRequest(type=kind, value=value, ttl=ttl))
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.get("/{domain_id}/dns/records")
def records(domain_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(db, user, domain_id)
    rows = db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id).order_by(DNSRecord.kind, DNSRecord.id))
    return [serialize(r) for r in rows]


@router.post("/{domain_id}/dns/records", status_code=201)
def add_record(domain_id: int, body: RecordRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    domain = owned(db, user, domain_id, True, require_active=True)
    clean_value = body.value.strip()
    _validate_rrset(domain, body.type, clean_value, body.ttl)
    rows = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id)))
    existing = next((r for r in rows if r.kind == body.type and r.value == clean_value), None)
    if existing and not existing.deleted:
        raise HTTPException(409, "Identical DNS record already exists")
    _validate_cname_rules(rows, body.type, exclude_id=existing.id if existing else None)
    now = datetime.now(timezone.utc)
    if existing:
        existing.ttl = body.ttl
        existing.dirty = True
        existing.deleted = False
        existing.sync_error = None
        existing.updated_at = now
        record = existing
        _record_history(db, domain_id, user.id, "restored", body.type, clean_value, body.ttl)
        record_user_event(db, user.id, "dns", "dns.restored", f"{domain.name} ({body.type})", f"Restored {body.type} record '{clean_value}'")
    else:
        record = DNSRecord(
            domain_id=domain_id,
            kind=body.type,
            value=clean_value,
            ttl=body.ttl,
            dirty=True,
            deleted=False,
            created_at=now,
            updated_at=now,
        )
        db.add(record)
        _record_history(db, domain_id, user.id, "created", body.type, clean_value, body.ttl)
        record_user_event(
            db,
            user.id,
            "dns",
            "dns.created",
            f"{domain.name} ({body.type})",
            f"Saved {body.type} record '{clean_value}'",
            notify_title="DNS configuration updated",
            notify_message=f"Added {body.type} record ({clean_value}) on '{domain.name}'. Pending operator sync.",
        )
    db.commit()
    db.refresh(record)
    return serialize(record)


@router.put("/{domain_id}/dns/records")
def save(domain_id: int, body: SaveRecordBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    domain = owned(db, user, domain_id, True, require_active=True)
    clean_value = body.value.strip()
    _validate_rrset(domain, body.type, clean_value, body.ttl)
    rows = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id)))
    now = datetime.now(timezone.utc)

    if body.record_id is not None:
        record = next((r for r in rows if r.id == body.record_id), None)
        if not record:
            raise HTTPException(404, "Record not found")
        if any(r.id != record.id and r.kind == body.type and r.value == clean_value for r in rows):
            raise HTTPException(409, "Identical DNS record already exists")
        _validate_cname_rules(rows, body.type, exclude_id=record.id)
        action = "restored" if record.deleted else "updated"
        record.kind = body.type
        record.value = clean_value
        record.ttl = body.ttl
        record.dirty = True
        record.deleted = False
        record.sync_error = None
        record.updated_at = now
        _record_history(db, domain_id, user.id, action, body.type, clean_value, body.ttl)
    else:
        exact = next((r for r in rows if r.kind == body.type and r.value == clean_value), None)
        if exact:
            _validate_cname_rules(rows, body.type, exclude_id=exact.id)
            action = "restored" if exact.deleted else "updated"
            exact.ttl = body.ttl
            exact.dirty = True
            exact.deleted = False
            exact.sync_error = None
            exact.updated_at = now
            record = exact
            _record_history(db, domain_id, user.id, action, body.type, clean_value, body.ttl)
        elif body.type == "CNAME":
            existing_cname = next((r for r in rows if r.kind == "CNAME"), None)
            _validate_cname_rules(rows, "CNAME", exclude_id=existing_cname.id if existing_cname else None)
            if existing_cname:
                existing_cname.value = clean_value
                existing_cname.ttl = body.ttl
                existing_cname.dirty = True
                existing_cname.deleted = False
                existing_cname.sync_error = None
                existing_cname.updated_at = now
                record = existing_cname
                _record_history(db, domain_id, user.id, "updated", "CNAME", clean_value, body.ttl)
            else:
                record = DNSRecord(
                    domain_id=domain_id,
                    kind="CNAME",
                    value=clean_value,
                    ttl=body.ttl,
                    dirty=True,
                    deleted=False,
                    created_at=now,
                    updated_at=now,
                )
                db.add(record)
                _record_history(db, domain_id, user.id, "created", "CNAME", clean_value, body.ttl)
        else:
            _validate_cname_rules(rows, body.type)
            record = DNSRecord(
                domain_id=domain_id,
                kind=body.type,
                value=clean_value,
                ttl=body.ttl,
                dirty=True,
                deleted=False,
                created_at=now,
                updated_at=now,
            )
            db.add(record)
            _record_history(db, domain_id, user.id, "created", body.type, clean_value, body.ttl)

    record_user_event(
        db,
        user.id,
        "dns",
        "dns.created",
        f"{domain.name} ({body.type})",
        f"Saved {body.type} record '{clean_value}'",
        notify_title="DNS configuration updated",
        notify_message=f"Saved {body.type} record ({clean_value}) on '{domain.name}'. Pending operator sync.",
    )
    db.commit()
    db.refresh(record)
    return serialize(record)


@router.patch("/{domain_id}/dns/records/{record_id}")
def update_record(
    domain_id: int,
    record_id: int,
    body: UpdateRecordBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    domain = owned(db, user, domain_id, True, require_active=True)
    rows = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id)))
    record = next((r for r in rows if r.id == record_id), None)
    if not record:
        raise HTTPException(404, "Record not found")
    clean_value = body.value.strip()
    _validate_rrset(domain, record.kind, clean_value, body.ttl)
    if any(r.id != record.id and r.kind == record.kind and r.value == clean_value for r in rows):
        raise HTTPException(409, "Identical DNS record already exists")
    _validate_cname_rules(rows, record.kind, exclude_id=record.id)
    now = datetime.now(timezone.utc)
    action = "restored" if record.deleted else "updated"
    record.value = clean_value
    record.ttl = body.ttl
    record.dirty = True
    record.deleted = False
    record.sync_error = None
    record.updated_at = now
    _record_history(db, domain_id, user.id, action, record.kind, clean_value, body.ttl)
    record_user_event(db, user.id, "dns", f"dns.{action}", f"{domain.name} ({record.kind})", f"{action.capitalize()} {record.kind} record '{clean_value}'")
    db.commit()
    db.refresh(record)
    return serialize(record)


@router.post("/{domain_id}/dns/records/{record_id}/retry")
def retry_record(domain_id: int, record_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(db, user, domain_id, True, require_active=True)
    record = db.scalar(select(DNSRecord).where(DNSRecord.domain_id == domain_id, DNSRecord.id == record_id))
    if not record:
        raise HTTPException(404, "Record not found")
    now = datetime.now(timezone.utc)
    record.dirty = True
    record.sync_error = None
    record.updated_at = now
    _record_history(db, domain_id, user.id, "retry_queued", record.kind, record.value, record.ttl)
    db.commit()
    db.refresh(record)
    return serialize(record)


@router.delete("/{domain_id}/dns/records/{target}", status_code=204)
def remove(domain_id: int, target: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(db, user, domain_id, True, require_active=True)
    now = datetime.now(timezone.utc)
    if target.isdigit():
        record = db.scalar(select(DNSRecord).where(DNSRecord.domain_id == domain_id, DNSRecord.id == int(target)))
        if not record:
            raise HTTPException(404, "Record not found")
        record.deleted = True
        record.dirty = True
        record.sync_error = None
        record.updated_at = now
        _record_history(db, domain_id, user.id, "deleted", record.kind, record.value, record.ttl)
        record_user_event(db, user.id, "dns", "dns.deleted", f"{domain_id} ({record.kind})", f"Queued deletion for {record.kind} '{record.value}'")
    else:
        if target not in TYPES:
            raise HTTPException(404, "Record not found")
        matches = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id, DNSRecord.kind == target)))
        if not matches:
            raise HTTPException(404, "Record not found")
        for record in matches:
            record.deleted = True
            record.dirty = True
            record.sync_error = None
            record.updated_at = now
            _record_history(db, domain_id, user.id, "deleted", record.kind, record.value, record.ttl)
        record_user_event(db, user.id, "dns", "dns.deleted", f"{domain_id} ({target})", f"Queued deletion for {target} records")
    db.commit()
    return Response(status_code=204)


@router.get("/{domain_id}/dns/history")
def history(
    domain_id: int,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    owned(db, user, domain_id)
    rows = db.scalars(
        select(DNSRecordHistory)
        .where(DNSRecordHistory.domain_id == domain_id)
        .order_by(DNSRecordHistory.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [
        {
            "id": r.id,
            "action": r.action,
            "type": r.kind,
            "value": r.value,
            "ttl": r.ttl,
            "detail": r.detail,
            "created_at": r.created_at,
        }
        for r in rows
    ]
