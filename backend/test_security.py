from security import RateLimiter
from test_auth import client
from test_domains import account
from main import app
from db import User, get_db
from sqlalchemy import select

def test_rate_limiter():
    limiter = RateLimiter(2)
    assert limiter.allow("one", 1)
    assert not limiter.allow("one", 1)
    assert limiter.allow("two", 1)
    assert not limiter.allow("three", 1)

def test_abuse_review(client):
    owner = account(client, "owner@example.com")
    client.post("/api/v1/domains", json={"name":"portfolio"}, headers=owner)
    result = client.post("/api/v1/abuse/reports", json={"name":"portfolio","reason":"Example abuse report for testing"}, headers=owner)
    assert result.status_code == 201
    assert client.get("/api/v1/admin/reports", headers=owner).status_code == 403
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        db.scalar(select(User).where(User.email == "owner@example.com")).is_admin = True
        db.commit()
    finally:
        gen.close()
    url = "/api/v1/admin/reports/" + str(result.json()["id"])
    assert client.patch(url, json={"status":"reviewed","note":"Test review"}, headers=owner).status_code == 200
    assert client.get("/api/v1/admin/audit", headers=owner).json()[0]["action"] == "report.reviewed"
    assert client.patch(url, json={"status":"dismissed","note":"Repeat review"}, headers=owner).status_code == 409


def test_rate_limiter_expiry_order(monkeypatch):
    import security
    clock = [0]
    monkeypatch.setattr(security.time, "monotonic", lambda: clock[0])
    limiter = RateLimiter(2)
    assert limiter.allow("one", 1)
    clock[0] = 10
    assert limiter.allow("two", 1)
    clock[0] = 61
    assert limiter.allow("one", 1)
    clock[0] = 71
    assert limiter.allow("three", 1)

def test_throttled_response_headers(client):
    for _ in range(10):
        client.post("/api/v1/auth/login", json={})
    response = client.post("/api/v1/auth/login/", json={})
    assert response.status_code == 429
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_duplicate_abuse_reports(client):
    owner = account(client, "owner@example.com")
    other = account(client, "other@example.com")
    assert client.post("/api/v1/domains", json={"name":"portfolio"}, headers=owner).status_code == 201
    url = "/api/v1/abuse/reports"
    body = {"name":"portfolio","reason":"Example report for testing"}
    assert client.post(url, json={**body,"reason":"             "},headers=owner).status_code == 422
    assert client.post(url,json=body,headers=owner).status_code == 201
    assert client.post(url,json=body,headers=owner).status_code == 409
    assert client.post(url,json=body,headers=other).status_code == 201

def test_open_report_quota(client):
    owner = account(client, "reporter@example.com")
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        from db import Domain, AbuseReport
        user = db.scalar(select(User).where(User.email == "reporter@example.com"))
        for i in range(10):
            db.add(AbuseReport(name=f"existing-{i}", reporter_id=user.id, reason="Synthetic report",status="open"))
        db.add(Domain(name="portfolio",owner_id=user.id))
        db.commit()
    finally:
        gen.close()
    assert client.post("/api/v1/abuse/reports",json={"name":"portfolio","reason":"Example quota test"},headers=owner).status_code == 429


def test_trusted_proxy_ip_extraction_and_spoof_prevention(monkeypatch):
    from starlette.requests import Request
    from security import extract_client_ip

    def make_req(peer_ip: str, xff: str | None = None):
        headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
        scope = {"type": "http", "method": "GET", "path": "/api/v1/domains", "headers": headers, "client": (peer_ip, 12345)}
        return Request(scope)

    # Without trusted proxies configured, X-Forwarded-For cannot spoof client IP
    monkeypatch.delenv("TRUSTED_PROXY_IPS", raising=False)
    assert extract_client_ip(make_req("198.51.100.5", "203.0.113.9")) == "198.51.100.5"

    # With trusted proxy configured, right-to-left walk ignores spoofed left entries
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "172.30.90.10/32,127.0.0.1")
    assert extract_client_ip(make_req("172.30.90.10", "1.2.3.4, 203.0.113.77")) == "203.0.113.77"
    assert extract_client_ip(make_req("198.51.100.5", "203.0.113.77")) == "198.51.100.5"


def test_database_rate_limiter_and_security_headers(client, monkeypatch, tmp_path):
    from db import Base, get_engine
    from security import DatabaseRateLimiter

    db_url = f"sqlite:///{(tmp_path / 'rl.db').as_posix()}"
    Base.metadata.create_all(get_engine(db_url))
    rl = DatabaseRateLimiter(db_url)
    assert rl.allow(("1.2.3.4", "auth"), limit=2, window=60) is True
    assert rl.allow(("1.2.3.4", "auth"), limit=2, window=60) is True
    assert rl.allow(("1.2.3.4", "auth"), limit=2, window=60) is False

    res = client.get("/health")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["Referrer-Policy"] == "no-referrer"
    assert res.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
    assert res.headers["Cross-Origin-Opener-Policy"] == "same-origin"
