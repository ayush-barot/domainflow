import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from db import Base, User, Domain, DNSRecord
from reconcile_dns import reconcile_one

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
