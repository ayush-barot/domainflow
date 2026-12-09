"""Build scoped PowerDNS changes. Live writes deliberately unavailable in preview."""
import ipaddress
import re
import os
import httpx
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from auth import current_user
from db import Domain, User, get_db

router = APIRouter(prefix="/api/v1/domains", tags=["dns"])
LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

def fqdn(value: str) -> str:
    name = value.strip().lower().rstrip(".")
    if len(name) > 253 or not all(LABEL.fullmatch(s) for s in name.split(".")):
        raise ValueError("Invalid DNS name")
    return name + "."

class RecordRequest(BaseModel):
    type: Literal["A", "AAAA", "CNAME", "TXT"]
    value: str = Field(min_length=1, max_length=253)
    ttl: int = Field(default=300, ge=60, le=86400)

def build_rrset(label: str, zone: str, record: RecordRequest):
    if not LABEL.fullmatch(label):
        raise ValueError("Invalid owner label")
    zone = fqdn(zone)
    owner = fqdn(label + "." + zone)
    if record.type in ("A", "AAAA"):
        address = ipaddress.ip_address(record.value)
        if address.version != (4 if record.type == "A" else 6):
            raise ValueError("Address family mismatch")
        if not address.is_global or address.is_multicast:
            raise ValueError("Public unicast address required")
        value = str(address)
    elif record.type == "CNAME":
        value = fqdn(record.value)
        if value == owner:
            raise ValueError("Self-referencing CNAME")
    else:
        if any(ord(c) < 32 or ord(c) > 126 for c in record.value):
            raise ValueError("TXT must contain printable ASCII")
        value = '"' + record.value.replace(chr(92), chr(92)*2).replace('"', chr(92)+'"') + '"'
    return {"name": owner, "type": record.type, "ttl": record.ttl,
            "changetype": "REPLACE", "records": [{"content": value, "disabled": False}]}

class PowerDNSClient:
    """Internal adapter; not exposed by a live write endpoint."""
    def __init__(self, base_url: str, api_key: str, zone: str, transport=None):
        self.zone = fqdn(zone)
        self.client = httpx.Client(base_url=base_url.rstrip("/") + "/", headers={"X-API-Key": api_key}, timeout=5, transport=transport, follow_redirects=False, trust_env=False)

    def close(self):
        self.client.close()

    def replace(self, label: str, record: RecordRequest):
        rrset = build_rrset(label, self.zone, record)
        self.apply([rrset])

    def apply(self, rrsets):
        response = self.client.patch("api/v1/servers/localhost/zones/" + self.zone, json={"rrsets": rrsets})
        response.raise_for_status()

@router.post("/{domain_id}/dns/preview")
def preview(domain_id: int, record: RecordRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    domain = db.scalar(select(Domain).where(Domain.id == domain_id, Domain.owner_id == user.id))
    if not domain:
        raise HTTPException(404, "Domain not found")
    try:
        rrset = build_rrset(domain.name, os.getenv("DNS_PARENT_ZONE", "domainflow.test"), record)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"rrset": rrset, "applied": False, "mode": "preview"}
