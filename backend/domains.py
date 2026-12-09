import re
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from auth import current_user
from billing import get_entitlements
from db import Domain, DNSRecord, User, get_db
from workspace_events import record_user_event

router = APIRouter(prefix="/api/v1/domains", tags=["domains"])
RESERVED = {"www", "api", "admin", "mail", "dns", "ns1", "ns2", "support", "app", "localhost", "autodiscover", "autoconfig", "status", "security", "abuse"}
LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

class DomainRequest(BaseModel):
    name: str = Field(max_length=253)

def normalize(raw):
    name = raw.strip().lower()
    if not LABEL.fullmatch(name):
        raise HTTPException(422, "Invalid DNS label")
    return name

def serialize(domain):
    return {
        "id": domain.id,
        "name": domain.name,
        "status": "suspended" if domain.suspended else "reserved",
        "suspended": domain.suspended,
        "suspended_reason": domain.suspended_reason,
        "dns_active": False,
        "created_at": domain.created_at.isoformat() if domain.created_at else None,
    }

@router.get("/availability")
def availability(name: str, db: Session = Depends(get_db)):
    name = normalize(name)
    reserved = name in RESERVED
    taken = db.scalar(select(Domain.id).where(Domain.name == name)) is not None
    return {"name": name, "available": not (reserved or taken), "reserved": reserved, "scope": "local_registry", "dns_active": False}

@router.post("", status_code=201)
def claim(body: DomainRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    name = normalize(body.name)
    if name in RESERVED:
        raise HTTPException(409, "Reserved name")
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    ent = get_entitlements(db, user)
    quota = ent["effective_domain_quota"]
    count = db.scalar(select(func.count()).select_from(Domain).where(Domain.owner_id == user.id))
    if count >= quota:
        label = "Five-domain" if quota == 5 else f"{quota}-domain"
        raise HTTPException(409, f"{label} account limit reached")
    domain = Domain(name=name, owner_id=user.id)
    db.add(domain)
    record_user_event(
        db,
        user.id,
        "domain",
        "domain.reserved",
        name,
        f"Reserved internal name '{name}'",
        notify_title="Domain reserved",
        notify_message=f"'{name}' has been reserved in your Nexora workspace.",
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Name already claimed")
    db.refresh(domain)
    return serialize(domain)

@router.get("")
def list_domains(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [serialize(d) for d in db.scalars(select(Domain).where(Domain.owner_id == user.id).order_by(Domain.id))]


@router.get("/{domain_id}")
def get_domain(domain_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    domain = db.scalar(select(Domain).where(Domain.id == domain_id, Domain.owner_id == user.id))
    if not domain:
        raise HTTPException(404, "Domain not found")
    rows = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain.id)))
    data = serialize(domain)
    data["record_count"] = sum(1 for r in rows if not r.deleted)
    data["pending_changes"] = sum(1 for r in rows if r.dirty)
    data["sync_errors"] = sum(1 for r in rows if r.sync_error)
    return data

@router.delete("/{domain_id}", status_code=204)
def release(domain_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    domain = db.scalar(select(Domain).where(Domain.id == domain_id, Domain.owner_id == user.id).with_for_update())
    if not domain:
        raise HTTPException(404, "Domain not found")
    if db.scalar(select(DNSRecord.id).where(DNSRecord.domain_id == domain_id).limit(1)) is not None:
        raise HTTPException(409, "DNS records must be removed and reconciled before releasing domain")
    released_name = domain.name
    db.delete(domain)
    record_user_event(
        db,
        user.id,
        "domain",
        "domain.released",
        released_name,
        f"Released reservation '{released_name}'",
        notify_title="Domain released",
        notify_message=f"Reservation '{released_name}' was released from your workspace.",
    )
    db.commit()
    return Response(status_code=204)
