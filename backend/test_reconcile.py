import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from db import Base, User, Domain, DNSRecord
from reconcile_dns import detect_drift, reconcile_one

class Adapter:
    zone = "domainflow.test."
    def __init__(self):
        self.fail = True
        self.changes = []
    def apply(self, changes):
        if self.fail:
            raise RuntimeError("mock DNS failure")
        self.changes = changes

def test_retry_and_cleanup():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(email="test@example.com", password_hash="unused")
        db.add(user)
        db.flush()
        domain = Domain(name="portfolio", owner_id=user.id)
        db.add(domain)
        db.flush()
        domain_id = domain.id
        db.add(DNSRecord(domain_id=domain_id, kind="A", value="8.8.8.8", ttl=300))
        db.commit()
        adapter = Adapter()
        with pytest.raises(RuntimeError):
            reconcile_one(db, adapter, domain_id)
        db.rollback()
        assert db.scalar(select(DNSRecord)).dirty
        adapter.fail = False
        reconcile_one(db, adapter, domain_id)
        assert not db.scalar(select(DNSRecord)).dirty
        assert adapter.changes[0]["changetype"] == "REPLACE"
        row = db.scalar(select(DNSRecord))
        row.deleted = row.dirty = True
        db.commit()
        reconcile_one(db, adapter, domain_id)
        assert db.scalar(select(DNSRecord)) is None
        assert adapter.changes[0]["changetype"] == "DELETE"
    engine.dispose()


def test_multi_value_rrset_and_drift_detection():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(email="multi@example.com", password_hash="unused")
        db.add(user)
        db.flush()
        domain = Domain(name="portfolio", owner_id=user.id)
        db.add(domain)
        db.flush()
        r1 = DNSRecord(domain_id=domain.id, kind="A", value="8.8.8.8", ttl=300)
        r2 = DNSRecord(domain_id=domain.id, kind="A", value="1.1.1.1", ttl=600)
        db.add_all([r1, r2])
        db.commit()

        adapter = Adapter()
        with pytest.raises(RuntimeError):
            reconcile_one(db, adapter, domain.id)
        assert "RuntimeError" in db.scalar(select(DNSRecord).where(DNSRecord.value == "8.8.8.8")).sync_error

        adapter.fail = False
        reconcile_one(db, adapter, domain.id)
        assert len(adapter.changes) == 1
        assert adapter.changes[0]["changetype"] == "REPLACE"
        assert adapter.changes[0]["ttl"] == 300
        assert {item["content"] for item in adapter.changes[0]["records"]} == {"8.8.8.8", "1.1.1.1"}

        # Deleting one value keeps REPLACE with the remaining value
        r1 = db.scalar(select(DNSRecord).where(DNSRecord.value == "8.8.8.8"))
        r1.deleted = True
        r1.dirty = True
        db.commit()
        reconcile_one(db, adapter, domain.id)
        assert adapter.changes[0]["changetype"] == "REPLACE"
        assert adapter.changes[0]["records"] == [{"content": "1.1.1.1", "disabled": False}]

        # Drift detection
        remaining = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain.id)))
        assert detect_drift(remaining, [{"name": "portfolio.domainflow.test.", "type": "A", "records": [{"content": "1.1.1.1"}]}], "portfolio", "domainflow.test") == []
        assert detect_drift(remaining, [], "portfolio", "domainflow.test") == [{"type": "A", "issue": "missing_remote_rrset"}]
    engine.dispose()


@pytest.mark.parametrize("kind,value,remote,ttl,expected", [
    ("A", "8.8.8.8", "1.1.1.1", 300, "record_content_mismatch"),
    ("A", "8.8.8.8", "8.8.8.8", 600, "ttl_mismatch"),
    ("CNAME", "example.org", "example.org.", 300, None),
    ("TXT", "verification-token", '"verification-token"', 300, None),
])
def test_drift_content_and_ttl(kind, value, remote, ttl, expected):
    row = DNSRecord(domain_id=1, kind=kind, value=value, ttl=300, deleted=False)
    result = detect_drift([row], [{"name": "portfolio.domainflow.test.", "type": kind, "ttl": ttl, "records": [{"content": remote}]}], "portfolio", "domainflow.test")
    assert result == ([{"type": kind, "issue": expected}] if expected else [])
