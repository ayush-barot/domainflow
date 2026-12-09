import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from db import Base, get_db
from main import app

@pytest.fixture
def client(monkeypatch):
    from security import RateLimiter
    monkeypatch.setattr('security.limiter', RateLimiter())
    monkeypatch.setenv("JWT_SECRET", "test-only-secret-not-for-production-123456")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    def override():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()
        engine.dispose()

def test_registration_login_and_me(client):
    body = {"email": "person@example.com", "password": "long-test-password"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 201
    assert client.post("/api/v1/auth/register", json=body).status_code == 409
    result = client.post("/api/v1/auth/login", json=body)
    assert result.status_code == 200
    headers = {"Authorization": "Bearer " + result.json()["access_token"]}
    assert client.get("/api/v1/auth/me", headers=headers).json()["email"] == body["email"]
    assert client.post("/api/v1/auth/login", json={**body, "password": "wrong-password-123"}).status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_password_change_revokes_old_session(client):
    body = {"email":"change@example.com","password":"original-password-123"}
    old = client.post("/api/v1/auth/register", json=body).json()["access_token"]
    headers = {"Authorization":"Bearer "+old}
    path = "/api/v1/auth/change-password"
    assert client.post(path, json={"current_password":"incorrect-password","new_password":"updated-password-123"},headers=headers).status_code == 401
    result = client.post(path, json={"current_password":body["password"],"new_password":"updated-password-123"},headers=headers)
    assert result.status_code == 200
    assert client.get("/api/v1/auth/me",headers=headers).status_code == 401
    assert client.get("/api/v1/auth/me",headers={"Authorization":"Bearer "+result.json()["access_token"]}).status_code == 200
    assert client.post("/api/v1/auth/login",json=body).status_code == 401
    assert client.post("/api/v1/auth/login",json={**body,"password":"updated-password-123"}).status_code == 200
