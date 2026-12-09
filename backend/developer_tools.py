import re
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import Literal
from sqlalchemy import select
from sqlalchemy.orm import Session
from db import Domain, get_db
from domains import RESERVED

router = APIRouter(prefix="/api/v1/tools", tags=["developer tools"])

class NamingRequest(BaseModel):
    keywords: str = Field(min_length=1, max_length=160)
    style: Literal["modern", "professional", "minimal", "startup", "developer", "creative"] = "modern"
    max_length: int = Field(default=24, ge=4, le=63)

def candidates(body):
    words = re.findall(r"[a-z0-9]+", body.keywords.lower())[:6]
    suffixes = {
        "modern": ["nova", "flow", "grid", "lab"],
        "professional": ["studio", "works", "group", "hub"],
        "minimal": ["io", "one", "base", "core"],
        "startup": ["launch", "build", "forge", "spark"],
        "developer": ["dev", "code", "stack", "kit"],
        "creative": ["pixel", "craft", "wave", "bloom"],
    }[body.style]
    result = []
    for base in dict.fromkeys(["".join(words[:2]), *words]):
        if not base:
            continue
        for name in [base, *[base + s for s in suffixes], *[s + base for s in suffixes]]:
            if 1 <= len(name) <= body.max_length and name not in RESERVED and name not in result:
                result.append(name)
    return result[:16]

@router.post("/names")
def names(body: NamingRequest, db: Session = Depends(get_db)):
    options = candidates(body)
    taken = set(db.scalars(select(Domain.name).where(Domain.name.in_(options)))) if options else set()
    return {"method": "rule_based", "scope": "local_registry", "suggestions": [{"name": n, "available": n not in taken} for n in options]}


from auth import current_user
from db import User, DNSRecord
from records import owned
from dns import RecordRequest, SUPPORTED_TYPES, build_rrset
import os

@router.get("/dns-health/{domain_id}")
def dns_health(domain_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    domain = owned(db, user, domain_id)
    rows = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id).order_by(DNSRecord.kind, DNSRecord.id)))
    live = [r for r in rows if not r.deleted]
    conflict = any(r.kind == "CNAME" for r in live) and len(live) > 1
    checks = []
    for row in rows:
        valid = True
        try:
            build_rrset(domain.name, os.getenv("DNS_PARENT_ZONE", "domainflow.test"), RecordRequest(type=row.kind, value=row.value, ttl=row.ttl))
        except ValueError:
            valid = False
        status = "deletion_pending" if row.deleted else "sync_error" if row.sync_error else "pending_sync" if row.dirty else "accepted_by_server"
        checks.append({"id": row.id, "type": row.kind, "value": row.value, "valid": valid, "status": status, "sync_error": row.sync_error})
    recommendations = []
    if not live:
        recommendations.append("Add a hosting record when you have a verified target.")
    if conflict:
        recommendations.append("Remove conflicting records before using CNAME.")
    if any(not c["valid"] for c in checks):
        recommendations.append("Review invalid stored record values and TTLs.")
    if any(r.sync_error for r in rows):
        recommendations.append("Review synchronization errors and retry pending records.")
    if any(r.dirty for r in rows):
        recommendations.append("Operator synchronization is required for pending changes.")
    return {"name": domain.name, "scope": "stored_configuration", "public_resolution": "not_checked", "tls": "not_checked", "connectivity": "not_checked", "conflict": conflict, "checks": checks, "recommendations": recommendations}


@router.get("/workspace-summary")
def workspace_summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from billing import get_entitlements
    ent = get_entitlements(db, user)
    quota = ent["effective_domain_quota"]
    domains = list(db.scalars(select(Domain).where(Domain.owner_id == user.id).order_by(Domain.created_at.desc(), Domain.id.desc())))
    records = list(db.scalars(select(DNSRecord).join(Domain, DNSRecord.domain_id == Domain.id).where(Domain.owner_id == user.id)))
    return {
        "reservations": len(domains),
        "quota": quota,
        "remaining": max(0, quota - len(domains)),
        "configured_domains": len({r.domain_id for r in records if not r.deleted}),
        "pending_changes": sum(1 for r in records if r.dirty),
        "pending_deletions": sum(1 for r in records if r.deleted),
        "record_types": {kind: sum(1 for r in records if r.kind == kind and not r.deleted) for kind in SUPPORTED_TYPES},
        "recent_reservations": [{"name": d.name, "created_at": d.created_at} for d in domains[:5]],
        "scope": "current_owned_registry",
        "public_dns_verified": False,
    }
