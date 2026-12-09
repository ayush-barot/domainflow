"""Durable desired DNS configuration; publishing is an offline operator action."""
import os
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from auth import current_user
from db import Domain, DNSRecord, User, get_db
from dns import RecordRequest, build_rrset

router = APIRouter(prefix="/api/v1/domains", tags=["dns records"])
TYPES = {"A", "AAAA", "CNAME", "TXT"}

def owned(db, user, domain_id, lock=False):
    query = select(Domain).where(Domain.id == domain_id, Domain.owner_id == user.id)
    domain = db.scalar(query.with_for_update() if lock else query)
    if not domain:
        raise HTTPException(404, "Domain not found")
    return domain

def serialize(record):
    return {"type": record.kind, "value": record.value, "ttl": record.ttl,
            "status": "pending" if record.dirty else "applied_to_server", "deleted": record.deleted}

@router.get("/{domain_id}/dns/records")
def records(domain_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(db, user, domain_id)
    return [serialize(r) for r in db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id).order_by(DNSRecord.kind))]

@router.put("/{domain_id}/dns/records")
def save(domain_id: int, body: RecordRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    domain = owned(db, user, domain_id, True)
    try:
        build_rrset(domain.name, os.getenv("DNS_PARENT_ZONE", "domainflow.test"), body)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    rows = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id)))
    if any(not r.deleted and r.kind != body.type and ("CNAME" in (r.kind, body.type)) for r in rows):
        raise HTTPException(409, "CNAME cannot coexist with other records")
    record = next((r for r in rows if r.kind == body.type), None)
    if record is None:
        record = DNSRecord(domain_id=domain_id, kind=body.type)
        db.add(record)
    record.value, record.ttl, record.dirty, record.deleted = body.value, body.ttl, True, False
    db.commit()
    db.refresh(record)
    return serialize(record)

@router.delete("/{domain_id}/dns/records/{kind}", status_code=204)
def remove(domain_id: int, kind: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(db, user, domain_id, True)
    record = db.scalar(select(DNSRecord).where(DNSRecord.domain_id == domain_id, DNSRecord.kind == kind))
    if not record or kind not in TYPES:
        raise HTTPException(404, "Record not found")
    record.deleted, record.dirty = True, True
    db.commit()
    return Response(status_code=204)
