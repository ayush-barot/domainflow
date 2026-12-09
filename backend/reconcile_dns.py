"""Explicit operator-only reconciliation for a dedicated, pre-created DNS zone."""
import os
import re
from sqlalchemy import select
from sqlalchemy.orm import Session
from db import Domain, DNSRecord, get_engine
from dns import PowerDNSClient, RecordRequest, fqdn, build_rrset

def reconcile_one(db, adapter, domain_id):
    domain = db.scalar(select(Domain).where(Domain.id == domain_id).with_for_update())
    if domain is None:
        return
    records = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id)))
    if not any(r.dirty for r in records):
        db.commit()
        return
    changes = []
    owner = fqdn(domain.name + "." + adapter.zone)
    # Delete tombstones before replacements, including CNAME transitions.
    for r in records:
        if r.deleted:
            changes.append({"name": owner, "type": r.kind, "changetype": "DELETE", "records": []})
    for r in records:
        if not r.deleted:
            changes.append(build_rrset(domain.name, adapter.zone, RecordRequest(type=r.kind, value=r.value, ttl=r.ttl)))
    adapter.apply(changes)
    for r in records:
        if r.deleted:
            db.delete(r)
        else:
            r.dirty = False
    db.commit()

def main():
    if os.getenv("DNS_PUBLISH_ENABLED") != "true":
        raise SystemExit("Publishing disabled")
    zone = os.environ["DNS_PARENT_ZONE"]
    labels = zone.strip().lower().rstrip(".").split(".")
    if len(zone) > 254 or len(labels) < 2 or labels[-1] in {"test", "example", "invalid", "localhost", "local"} or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels):
        raise SystemExit("Use a delegated operator-controlled zone")
    adapter = PowerDNSClient(os.environ["PDNS_API_URL"], os.environ["PDNS_API_KEY"], zone)
    failed = 0
    try:
        with Session(get_engine(os.environ["DATABASE_URL"])) as db:
            ids = list(db.scalars(select(DNSRecord.domain_id).where(DNSRecord.dirty.is_(True)).distinct()))
            db.rollback()
            for domain_id in ids:
                try:
                    reconcile_one(db, adapter, domain_id)
                except Exception:
                    db.rollback()
                    failed += 1
                    print(f"Domain ID {domain_id}: synchronization failed; pending for retry")
    finally:
        adapter.close()
    if failed:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
