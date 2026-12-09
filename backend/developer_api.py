"""Developer API key management (JWT-only) and scoped API-key endpoints (/api/v1/dev)."""
from datetime import datetime, timedelta, timezone
import hashlib
import os
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auth import as_utc, current_user
from billing import get_entitlements
from db import ApiKey, DNSRecord, Domain, User, get_db
from dns import RecordRequest, build_rrset
from domains import RESERVED, normalize, serialize as serialize_domain
from records import _record_history, _validate_cname_rules, _validate_rrset, serialize as serialize_record
from security import active_rate_limiter
from workspace_events import record_user_event

keys_router = APIRouter(prefix="/api/v1/developer/keys", tags=["developer keys"])
dev_router = APIRouter(prefix="/api/v1/dev", tags=["developer api"])

ALLOWED_SCOPES = ("domains:read", "domains:write", "dns:read", "dns:write", "tools:read")
MAX_ACTIVE_KEYS = 10
API_KEY_RATE_LIMIT = 60


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class CreateKeyRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    scopes: list[Literal["domains:read", "domains:write", "dns:read", "dns:write", "tools:read"]] = Field(min_length=1, max_length=5)
    expires_in_days: int | None = Field(default=90, ge=1, le=365)


def serialize_key(k: ApiKey) -> dict:
    now = datetime.now(timezone.utc)
    expired = k.expires_at is not None and as_utc(k.expires_at) <= now
    return {
        "id": k.id,
        "name": k.name,
        "key_prefix": k.key_prefix,
        "scopes": [s for s in k.scopes.split(",") if s],
        "expires_at": k.expires_at,
        "revoked_at": k.revoked_at,
        "last_used_at": k.last_used_at,
        "usage_count": k.usage_count,
        "created_at": k.created_at,
        "active": k.revoked_at is None and not expired,
    }


@keys_router.get("")
def list_keys(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.id.desc()))
    return [serialize_key(k) for k in rows]


@keys_router.post("", status_code=201)
def create_key(body: CreateKeyRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    clean_name = body.name.strip()
    if len(clean_name) < 2:
        raise HTTPException(422, "Key name must contain at least 2 non-space characters")
    now = datetime.now(timezone.utc)
    active_count = sum(
        1
        for k in db.scalars(select(ApiKey).where(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None)))
        if k.expires_at is None or as_utc(k.expires_at) > now
    )
    if active_count >= MAX_ACTIVE_KEYS:
        raise HTTPException(409, f"Maximum of {MAX_ACTIVE_KEYS} active API keys reached")

    unique_scopes = list(dict.fromkeys(body.scopes))
    raw_secret = f"nxk_{secrets.token_urlsafe(32)}"
    prefix = raw_secret[:12]
    expires_at = now + timedelta(days=body.expires_in_days) if body.expires_in_days else None

    row = ApiKey(
        user_id=user.id,
        name=clean_name,
        key_prefix=prefix,
        key_hash=hash_api_key(raw_secret),
        scopes=",".join(unique_scopes),
        expires_at=expires_at,
        created_at=now,
    )
    db.add(row)
    record_user_event(
        db,
        user.id,
        "api",
        "api_key.created",
        prefix,
        f"Created API key '{clean_name}' with scopes {', '.join(unique_scopes)}",
        notify_title="Developer API key created",
        notify_message=f"API key '{clean_name}' ({prefix}...) was created. Store it securely; it is shown only once.",
    )
    db.commit()
    db.refresh(row)
    data = serialize_key(row)
    # Returned once on creation; never logged or stored in plaintext.
    data["api_key"] = raw_secret
    return data


@keys_router.delete("/{key_id}", status_code=204)
def revoke_key(key_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(ApiKey).where(ApiKey.id == key_id, ApiKey.user_id == user.id))
    if not row or row.revoked_at is not None:
        raise HTTPException(404, "API key not found")
    row.revoked_at = datetime.now(timezone.utc)
    record_user_event(
        db,
        user.id,
        "api",
        "api_key.revoked",
        row.key_prefix,
        f"Revoked API key '{row.name}'",
        notify_title="Developer API key revoked",
        notify_message=f"API key '{row.name}' ({row.key_prefix}...) has been revoked.",
    )
    db.commit()
    return Response(status_code=204)


def current_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> tuple[ApiKey, User]:
    if not x_api_key or not x_api_key.startswith("nxk_"):
        raise HTTPException(401, "Valid X-API-Key header required")
    key_row = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_api_key(x_api_key.strip())).with_for_update())
    now = datetime.now(timezone.utc)
    if not key_row or key_row.revoked_at is not None:
        raise HTTPException(401, "Invalid or revoked API key")
    if key_row.expires_at is not None and as_utc(key_row.expires_at) <= now:
        raise HTTPException(401, "Expired API key")
    user = db.get(User, key_row.user_id)
    if not user or not user.is_active:
        raise HTTPException(403, "Account unavailable")
    if not active_rate_limiter().allow(("apikey", key_row.id), API_KEY_RATE_LIMIT, 60):
        raise HTTPException(429, "API key rate limit exceeded", headers={"Retry-After": "60"})
    key_row.last_used_at = now
    key_row.usage_count += 1
    db.commit()
    db.refresh(key_row)
    return key_row, user


def require_scope(scope: str):
    def _checker(auth_ctx: tuple[ApiKey, User] = Depends(current_api_key)) -> tuple[ApiKey, User]:
        key_row, user = auth_ctx
        granted = set(s for s in key_row.scopes.split(",") if s)
        if scope not in granted:
            raise HTTPException(403, f"API key missing required scope: {scope}")
        return key_row, user

    return _checker


@dev_router.get("/whoami")
def dev_whoami(auth_ctx: tuple[ApiKey, User] = Depends(current_api_key)):
    key_row, user = auth_ctx
    return {
        "key_id": key_row.id,
        "key_name": key_row.name,
        "key_prefix": key_row.key_prefix,
        "scopes": [s for s in key_row.scopes.split(",") if s],
        "usage_count": key_row.usage_count,
        "last_used_at": key_row.last_used_at,
        "owner_id": user.id,
        "owner_email": user.email,
        "admin_access": False,
    }


@dev_router.get("/availability")
def dev_availability(
    name: str,
    auth_ctx: tuple[ApiKey, User] = Depends(current_api_key),
    db: Session = Depends(get_db),
):
    key_row, _ = auth_ctx
    granted = set(s for s in key_row.scopes.split(",") if s)
    if not ({"tools:read", "domains:read"} & granted):
        raise HTTPException(403, "API key missing required scope: tools:read or domains:read")
    clean = normalize(name)
    reserved = clean in RESERVED
    taken = db.scalar(select(Domain.id).where(Domain.name == clean)) is not None
    return {"name": clean, "available": not (reserved or taken), "reserved": reserved, "scope": "local_registry", "dns_active": False}


@dev_router.get("/domains")
def dev_list_domains(
    auth_ctx: tuple[ApiKey, User] = Depends(require_scope("domains:read")),
    db: Session = Depends(get_db),
):
    _, user = auth_ctx
    rows = db.scalars(select(Domain).where(Domain.owner_id == user.id).order_by(Domain.id))
    return [serialize_domain(d) for d in rows]


class DevDomainBody(BaseModel):
    name: str = Field(max_length=253)


@dev_router.post("/domains", status_code=201)
def dev_reserve_domain(
    body: DevDomainBody,
    auth_ctx: tuple[ApiKey, User] = Depends(require_scope("domains:write")),
    db: Session = Depends(get_db),
):
    key_row, user = auth_ctx
    clean = normalize(body.name)
    if clean in RESERVED:
        raise HTTPException(409, "Reserved name")
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    ent = get_entitlements(db, user)
    quota = ent["effective_domain_quota"]
    count = db.scalar(select(func.count()).select_from(Domain).where(Domain.owner_id == user.id))
    if count >= quota:
        raise HTTPException(409, f"{quota}-domain account limit reached")
    if db.scalar(select(Domain.id).where(Domain.name == clean)) is not None:
        raise HTTPException(409, "Name already claimed")
    domain = Domain(name=clean, owner_id=user.id)
    db.add(domain)
    record_user_event(
        db,
        user.id,
        "domain",
        "domain.reserved",
        clean,
        f"Reserved via API key '{key_row.name}'",
        notify_title="Domain reserved",
        notify_message=f"'{clean}' was reserved via Developer API key '{key_row.name}'.",
    )
    db.commit()
    db.refresh(domain)
    return serialize_domain(domain)


@dev_router.get("/domains/{domain_id}/dns")
def dev_list_dns(
    domain_id: int,
    auth_ctx: tuple[ApiKey, User] = Depends(require_scope("dns:read")),
    db: Session = Depends(get_db),
):
    _, user = auth_ctx
    domain = db.scalar(select(Domain).where(Domain.id == domain_id, Domain.owner_id == user.id))
    if not domain:
        raise HTTPException(404, "Domain not found")
    rows = db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id).order_by(DNSRecord.kind, DNSRecord.id))
    return [serialize_record(r) for r in rows]


@dev_router.post("/domains/{domain_id}/dns", status_code=201)
def dev_add_dns(
    domain_id: int,
    body: RecordRequest,
    auth_ctx: tuple[ApiKey, User] = Depends(require_scope("dns:write")),
    db: Session = Depends(get_db),
):
    key_row, user = auth_ctx
    domain = db.scalar(select(Domain).where(Domain.id == domain_id, Domain.owner_id == user.id).with_for_update())
    if not domain:
        raise HTTPException(404, "Domain not found")
    if domain.suspended:
        raise HTTPException(403, "Domain is suspended by moderation")
    clean_value = body.value.strip()
    _validate_rrset(domain, body.type, clean_value, body.ttl)
    rows = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id)))
    if any(r.kind == body.type and r.value == clean_value and not r.deleted for r in rows):
        raise HTTPException(409, "Identical DNS record already exists")
    _validate_cname_rules(rows, body.type)
    now = datetime.now(timezone.utc)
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
    _record_history(db, domain_id, user.id, "created", body.type, clean_value, body.ttl, detail=f"via API key {key_row.key_prefix}")
    record_user_event(
        db,
        user.id,
        "dns",
        "dns.created",
        f"{domain.name} ({body.type})",
        f"Added {body.type} {clean_value} via API key '{key_row.name}'",
    )
    db.commit()
    db.refresh(record)
    return serialize_record(record)
