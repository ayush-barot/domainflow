from test_auth import client
from test_domains import account
from db import User, get_db
from main import app
from sqlalchemy import select

def test_admin_permissions(client):
    headers = account(client, "operator@example.com")
    assert client.get("/api/v1/admin/stats").status_code == 401
    for path in ("stats", "users", "domains"):
        assert client.get("/api/v1/admin/" + path, headers=headers).status_code == 403
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        user = db.scalar(select(User).where(User.email == "operator@example.com"))
        user.is_admin = True
        db.commit()
    finally:
        gen.close()
    assert client.get("/api/v1/admin/stats", headers=headers).json()["users"] == 1
    rows = client.get("/api/v1/admin/users", headers=headers).json()
    assert rows[0]["is_admin"] is True
    assert "password_hash" not in rows[0]
    assert client.get("/api/v1/admin/domains", headers=headers).json() == []
    assert client.get("/api/v1/admin/users?limit=101", headers=headers).status_code == 422

def test_registration_cannot_grant_admin(client):
    result = client.post("/api/v1/auth/register", json={"email":"normal@example.com","password":"long-test-password","is_admin":True})
    assert result.status_code == 201
    headers = {"Authorization":"Bearer " + result.json()["access_token"]}
    assert client.get("/api/v1/admin/stats", headers=headers).status_code == 403


def test_admin_search_and_owner_details(client):
    headers = account(client, "operator@example.com")
    owner = account(client, "customer@example.com")
    assert client.post("/api/v1/domains",json={"name":"portfolio"},headers=owner).status_code == 201
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        db.scalar(select(User).where(User.email=="operator@example.com")).is_admin=True
        db.commit()
    finally:
        gen.close()
    assert client.get("/api/v1/admin/domains?q=portfolio",headers=owner).status_code==403
    rows=client.get("/api/v1/admin/domains?q=CUSTOMER",headers=headers).json()
    assert len(rows)==1 and rows[0]["owner_email"]=="customer@example.com"
    assert rows[0]["created_at"] and rows[0]["name"]=="portfolio"
    assert client.get("/api/v1/admin/domains?q=missing",headers=headers).json()==[]
    assert len(client.get("/api/v1/admin/users?q=customer",headers=headers).json())==1
    assert client.get("/api/v1/admin/users?q=%25",headers=headers).json()==[]


def test_admin_analytics_and_csv_exports(client):
    admin_headers = account(client, "analytics-admin@example.com")
    user_headers = account(client, "=evil@example.com")
    domain = client.post("/api/v1/domains", json={"name": "analytics-site"}, headers=user_headers).json()
    did = domain["id"]
    client.put(f"/api/v1/domains/{did}/dns/records", json={"type": "A", "value": "8.8.8.8", "ttl": 300}, headers=user_headers)
    client.post("/api/v1/abuse/reports", json={"name": "analytics-site", "reason": "Synthetic analytics test report"}, headers=user_headers)

    assert client.get("/api/v1/admin/analytics", headers=user_headers).status_code == 403
    assert client.get("/api/v1/admin/export/users", headers=user_headers).status_code == 403

    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        db.scalar(select(User).where(User.email == "analytics-admin@example.com")).is_admin = True
        db.commit()
    finally:
        gen.close()

    assert client.get("/api/v1/admin/analytics?days=6", headers=admin_headers).status_code == 422
    assert client.get("/api/v1/admin/analytics?days=91", headers=admin_headers).status_code == 422
    data = client.get("/api/v1/admin/analytics?days=7", headers=admin_headers).json()
    assert len(data["reservations"]) == 7
    assert data["reservations"][-1]["count"] == 1
    assert data["pending_records"] == 1
    assert data["pending_deletions"] == 0
    assert data["open_reports"] == 1

    users_csv = client.get("/api/v1/admin/export/users", headers=admin_headers)
    assert users_csv.status_code == 200
    assert users_csv.headers["cache-control"] == "no-store"
    assert "'=evil@example.com" in users_csv.text

    domains_csv = client.get("/api/v1/admin/export/domains", headers=admin_headers)
    assert domains_csv.status_code == 200
    assert "analytics-site" in domains_csv.text
    assert "'=evil@example.com" in domains_csv.text
    assert client.get("/api/v1/admin/export/unknown", headers=admin_headers).status_code == 404
