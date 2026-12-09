"""Explicit operator-only reconciliation for a dedicated, pre-created DNS zone."""
from collections import defaultdict
from datetime import datetime, timezone
import os
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from db import DNSRecord, DNSRecordHistory, Domain, get_engine
from dns import PowerDNSClient, build_rrset_group, format_record_content, fqdn


def reconcile_one(db: Session, adapter, domain_id: int):
    domain = db.scalar(select(Domain).where(Domain.id == domain_id).with_for_update())
    if domain is None or domain.suspended:
        db.commit()
        return
    records = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id).order_by(DNSRecord.kind, DNSRecord.id)))
    if not any(r.dirty for r in records):
        db.commit()
        return

    grouped: dict[str, list[DNSRecord]] = defaultdict(list)
    for r in records:
        grouped[r.kind].append(r)

    changes = []
    owner = fqdn(domain.name + "." + adapter.zone)
    # Delete tombstoned RRsets before replacements, including CNAME transitions.
    for kind, group in grouped.items():
        if not any(r.dirty for r in group):
            continue
        active = [r for r in group if not r.deleted]
        if not active:
            changes.append({"name": owner, "type": kind, "changetype": "DELETE", "records": []})

    for kind, group in grouped.items():
        if not any(r.dirty for r in group):
            continue
        active = [r for r in group if not r.deleted]
        if active:
            changes.append(build_rrset_group(domain.name, adapter.zone, kind, [(r.value, r.ttl) for r in active]))

    now = datetime.now(timezone.utc)
    try:
        adapter.apply(changes)
    except Exception as exc:
        err_text = f"{type(exc).__name__}: {str(exc)}"[:250]
        for r in records:
            if r.dirty:
                r.sync_error = err_text
                r.updated_at = now
        db.commit()
        raise

    for r in records:
        if r.deleted:
            db.delete(r)
        elif r.dirty:
            r.dirty = False
            r.sync_error = None
            r.last_synced_at = now
            r.updated_at = now
            db.add(
                DNSRecordHistory(
                    domain_id=domain_id,
                    actor_id=domain.owner_id,
                    action="synced",
                    kind=r.kind,
                    value=r.value,
                    ttl=r.ttl,
                )
            )
    db.commit()


def detect_drift(records: list[DNSRecord], remote_rrsets: list[dict], domain_name: str, zone: str) -> list[dict]:
    """Compare active local desired state against authoritative zone RRsets without mutating remote DNS."""
    owner = fqdn(domain_name + "." + zone)
    desired: dict[str, set[str]] = defaultdict(set)
    desired_ttl: dict[str, int] = {}
    for r in records:
        if not r.deleted:
            _, content = format_record_content(domain_name, zone, r.kind, r.value)
            desired[r.kind].add(content)
            desired_ttl[r.kind] = min(desired_ttl.get(r.kind, r.ttl), r.ttl)
    remote_map: dict[str, set[str]] = defaultdict(set)
    remote_ttl: dict[str, int] = {}
    for rr in remote_rrsets:
        if str(rr.get("name", "")).lower() == owner:
            rtype = str(rr.get("type", ""))
            if isinstance(rr.get("ttl"), int):
                remote_ttl[rtype] = rr["ttl"]
            for item in rr.get("records", []):
                if not item.get("disabled"):
                    remote_map[rtype].add(str(item.get("content", "")).strip())
    drifts = []
    for kind in sorted(set(desired) | set(remote_map)):
        if kind not in desired:
            drifts.append({"type": kind, "issue": "unexpected_remote_rrset"})
        elif kind not in remote_map:
            drifts.append({"type": kind, "issue": "missing_remote_rrset"})
        elif len(desired[kind]) != len(remote_map[kind]):
            drifts.append({"type": kind, "issue": "record_count_mismatch"})
        elif desired[kind] != remote_map[kind]:
            drifts.append({"type": kind, "issue": "record_content_mismatch"})
        elif kind in remote_ttl and desired_ttl[kind] != remote_ttl[kind]:
            drifts.append({"type": kind, "issue": "ttl_mismatch"})
    return drifts


def main():
    if os.getenv("DNS_PUBLISH_ENABLED") != "true":
        raise SystemExit("Publishing disabled")
    zone = os.environ["DNS_PARENT_ZONE"]
    labels = zone.strip().lower().rstrip(".").split(".")
    if (
        len(zone) > 254
        or len(labels) < 2
        or labels[-1] in {"test", "example", "invalid", "localhost", "local"}
        or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
    ):
        raise SystemExit("Use a delegated operator-controlled zone")
    provider = os.getenv("DNS_PROVIDER", "powerdns")
    if provider == "cloudflare":
        from cloudflare_dns import CloudflareDNSClient
        adapter = CloudflareDNSClient(os.environ["CF_DNS_API_TOKEN"], os.environ["CF_DNS_ZONE_ID"], zone)
    elif provider == "powerdns":
        adapter = PowerDNSClient(os.environ["PDNS_API_URL"], os.environ["PDNS_API_KEY"], zone)
    else:
        raise SystemExit("Unsupported DNS provider")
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
