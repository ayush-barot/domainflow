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
