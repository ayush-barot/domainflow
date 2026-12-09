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
