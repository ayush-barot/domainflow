"""Build scoped PowerDNS changes. Live writes deliberately unavailable in preview."""
import ipaddress
import os
import re
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import current_user
from db import Domain, User, get_db

router = APIRouter(prefix="/api/v1/domains", tags=["dns"])
LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
SUPPORTED_TYPES = ("A", "AAAA", "CNAME", "TXT", "MX", "CAA", "SRV")


def fqdn(value: str) -> str:
    name = value.strip().lower().rstrip(".")
    if not name or len(name) > 253 or not all(LABEL.fullmatch(s) for s in name.split(".")):
        raise ValueError("Invalid DNS name")
    return name + "."


class RecordRequest(BaseModel):
    type: Literal["A", "AAAA", "CNAME", "TXT", "MX", "CAA", "SRV"]
    value: str = Field(min_length=1, max_length=253)
    ttl: int = Field(default=300, ge=60, le=86400)


def _parse_uint16(raw: str, field_name: str) -> int:
    if not raw.isdigit():
        raise ValueError(f"Invalid {field_name}")
    num = int(raw)
    if not 0 <= num <= 65535:
        raise ValueError(f"{field_name} must be between 0 and 65535")
    return num


def format_record_content(label: str, zone: str, record_type: str, raw_value: str) -> tuple[str, str]:
    """Validate a record value and return (owner_fqdn, formatted_powerdns_content)."""
    if not LABEL.fullmatch(label):
        raise ValueError("Invalid owner label")
    zone_fqdn = fqdn(zone)
    owner = fqdn(label + "." + zone_fqdn)
    raw = raw_value.strip()
    if not raw:
        raise ValueError("Record value cannot be empty")

    if record_type in ("A", "AAAA"):
        address = ipaddress.ip_address(raw)
        if address.version != (4 if record_type == "A" else 6):
            raise ValueError("Address family mismatch")
        if not address.is_global or address.is_multicast:
            raise ValueError("Public unicast address required")
        content = str(address)
    elif record_type == "CNAME":
        content = fqdn(raw)
        if content == owner:
            raise ValueError("Self-referencing CNAME")
    elif record_type == "TXT":
        if any(ord(c) < 32 or ord(c) > 126 for c in raw):
            raise ValueError("TXT must contain printable ASCII")
        content = '"' + raw.replace(chr(92), chr(92) * 2).replace('"', chr(92) + '"') + '"'
    elif record_type == "MX":
        parts = raw.split()
        if len(parts) != 2:
            raise ValueError("MX must be formatted as '<priority> <hostname>' (e.g. 10 mail.example.org)")
        priority = _parse_uint16(parts[0], "MX priority")
        target = fqdn(parts[1])
        content = f"{priority} {target}"
    elif record_type == "CAA":
        parts = raw.split(None, 2)
        if len(parts) != 3:
            raise ValueError("CAA must be formatted as '<flags> <tag> <value>' (e.g. 0 issue letsencrypt.org)")
        if not parts[0].isdigit() or not (0 <= int(parts[0]) <= 255):
            raise ValueError("CAA flags must be between 0 and 255")
        flags = int(parts[0])
        tag = parts[1].lower()
        if tag not in {"issue", "issuewild", "iodef"}:
            raise ValueError("CAA tag must be issue, issuewild, or iodef")
        val = parts[2].strip()
        if len(val) >= 2 and val.startswith('"') and val.endswith('"'):
            val = val[1:-1]
        if not val or any(ord(c) < 32 or ord(c) > 126 for c in val):
            raise ValueError("CAA value must be non-empty printable ASCII")
        escaped = val.replace(chr(92), chr(92) * 2).replace('"', chr(92) + '"')
        content = f'{flags} {tag} "{escaped}"'
    elif record_type == "SRV":
        parts = raw.split()
        if len(parts) != 4:
            raise ValueError("SRV must be formatted as '<priority> <weight> <port> <target>'")
        priority = _parse_uint16(parts[0], "SRV priority")
        weight = _parse_uint16(parts[1], "SRV weight")
        port = _parse_uint16(parts[2], "SRV port")
        target = "." if parts[3] == "." else fqdn(parts[3])
        content = f"{priority} {weight} {port} {target}"
    else:
        raise ValueError("Unsupported DNS record type")

    return owner, content


def build_rrset(label: str, zone: str, record: RecordRequest):
    owner, content = format_record_content(label, zone, record.type, record.value)
    return {
        "name": owner,
        "type": record.type,
        "ttl": record.ttl,
        "changetype": "REPLACE",
        "records": [{"content": content, "disabled": False}],
    }


def build_rrset_group(label: str, zone: str, kind: str, records: list[tuple[str, int]]):
    """Build a single multi-value PowerDNS RRset for all active records of a given type."""
    if not records:
        raise ValueError("No active records for RRset")
    contents = []
    min_ttl = min(ttl for _, ttl in records)
    owner = None
    for raw_value, _ in records:
        owner, content = format_record_content(label, zone, kind, raw_value)
        contents.append({"content": content, "disabled": False})
    return {
        "name": owner,
        "type": kind,
        "ttl": min_ttl,
        "changetype": "REPLACE",
        "records": contents,
    }


class PowerDNSClient:
    """Internal adapter; not exposed by a live write endpoint."""

    def __init__(self, base_url: str, api_key: str, zone: str, transport=None):
        self.zone = fqdn(zone)
        self.client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"X-API-Key": api_key},
            timeout=5,
            transport=transport,
            follow_redirects=False,
            trust_env=False,
        )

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
