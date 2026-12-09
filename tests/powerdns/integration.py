"""CI-only integration: never use real credentials or public DNS."""
import subprocess
import time
import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from db import Base, User, Domain, DNSRecord
from dns import PowerDNSClient
from reconcile_dns import reconcile_one, detect_drift

BASE = "http://127.0.0.1:18081"
KEY = "ci-local-only-key"
ZONE = "nexora.test."
OWNER = "portfolio." + ZONE
PATH = "/api/v1/servers/localhost/zones"

def query(kind, expected):
    for _ in range(20):
        answer = subprocess.check_output(
            ["dig", "@127.0.0.1", "-p", "15353", OWNER, kind,
             "+short", "+norecurse", "+time=1", "+tries=1"], text=True
        ).strip().splitlines()
        if set(answer) == set(expected):
            return
        time.sleep(0.5)
    raise AssertionError(f"Unexpected {kind} answer: {answer!r}; expected {expected!r}")

def main():
    with httpx.Client(base_url=BASE, headers={"X-API-Key": KEY}, timeout=5) as api:
        response = api.post(PATH, json={
            "name": ZONE, "kind": "Native", "nameservers": ["ns1.nexora.test."]
        })
        response.raise_for_status()
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        adapter = PowerDNSClient(BASE, KEY, ZONE)
        try:
            with Session(engine) as db:
                user = User(email="dns-ci@example.com", password_hash="unused")
                db.add(user)
                db.flush()
                domain = Domain(name="portfolio", owner_id=user.id)
                db.add(domain)
                db.flush()
                domain_id = domain.id
                row = DNSRecord(domain_id=domain_id, kind="A", value="8.8.8.8", ttl=300)
                db.add(row)
                db.commit()
                reconcile_one(db, adapter, domain_id)
                query("A", ["8.8.8.8"])
                row = db.scalar(select(DNSRecord))
                assert not row.dirty
                row.value = "1.1.1.1"
                row.dirty = True
                db.commit()
                reconcile_one(db, adapter, domain_id)
                query("A", ["1.1.1.1"])
                remote = api.get(PATH + "/" + ZONE)
                remote.raise_for_status()
                assert detect_drift([row], remote.json()["rrsets"], "portfolio", ZONE) == []
                row.deleted = True
                row.dirty = True
                db.commit()
                reconcile_one(db, adapter, domain_id)
                query("A", [])
                assert db.scalar(select(DNSRecord)) is None
                print("PASS: authoritative A record create, update, drift check, and removal")
        finally:
            adapter.close()
            engine.dispose()

if __name__ == "__main__":
    main()
