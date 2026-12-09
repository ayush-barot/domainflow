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


def test_session_refresh_rotation_and_logout_revocation(client):
    body = {"email": "sessions@example.com", "password": "long-test-password"}
    reg = client.post("/api/v1/auth/register", json=body)
    assert reg.status_code == 201
    first_access = reg.json()["access_token"]
    first_refresh = client.cookies.get("nexora_refresh")
    assert first_refresh

    # Rotate refresh token
    refreshed = client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    second_access = refreshed.json()["access_token"]
    second_refresh = client.cookies.get("nexora_refresh")
    assert second_refresh and second_refresh != first_refresh

    # Old rotated refresh token must fail
    client.cookies.set("nexora_refresh", first_refresh)
    assert client.post("/api/v1/auth/refresh").status_code == 401

    # Restore valid refresh cookie, inspect sessions, and test logout revocation
    client.cookies.set("nexora_refresh", second_refresh)
    sessions = client.get("/api/v1/auth/sessions", headers={"Authorization": "Bearer " + second_access}).json()
    assert len(sessions) == 1 and sessions[0]["current"] is True

    assert client.post("/api/v1/auth/logout", headers={"Authorization": "Bearer " + second_access}).status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + second_access}).status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_email_verification_password_reset_and_profile(client, monkeypatch):
    import auth
    outbox = {"verify": [], "reset": []}

    class InMemoryEmailAdapter:
        mode = "test_outbox"

        def send_verification(self, recipient: str, raw_token: str) -> None:
            outbox["verify"].append((recipient, raw_token))

        def send_password_reset(self, recipient: str, raw_token: str) -> None:
            outbox["reset"].append((recipient, raw_token))

    monkeypatch.setattr(auth, "get_email_adapter", lambda: InMemoryEmailAdapter())

    body = {"email": "verify@example.com", "password": "initial-password-123"}
    reg = client.post("/api/v1/auth/register", json=body).json()
    headers = {"Authorization": "Bearer " + reg["access_token"]}

    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["email_verified"] is False
    assert me["created_at"] is not None

    # Update profile
    updated = client.patch("/api/v1/auth/profile", json={"display_name": "  Nexora Builder  "}, headers=headers).json()
    assert updated["display_name"] == "Nexora Builder"

    # Request and confirm email verification
    req = client.post("/api/v1/auth/verify-email/request", headers=headers)
    assert req.status_code == 200
    assert req.json()["email_verified"] is False
    assert len(outbox["verify"]) == 1
    verify_token = outbox["verify"][0][1]

    conf = client.post("/api/v1/auth/verify-email/confirm", json={"token": verify_token})
    assert conf.status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).json()["email_verified"] is True
    # Single-use token cannot be replayed
    assert client.post("/api/v1/auth/verify-email/confirm", json={"token": verify_token}).status_code == 400

    # Forgot password (unknown email returns same 200 response without creating token)
    unknown = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert len(outbox["reset"]) == 0

    forgot = client.post("/api/v1/auth/forgot-password", json={"email": body["email"]})
    assert forgot.status_code == 200
    assert len(outbox["reset"]) == 1
    reset_token = outbox["reset"][0][1]

    reset = client.post("/api/v1/auth/reset-password", json={"token": reset_token, "new_password": "brand-new-password-456"})
    assert reset.status_code == 200
    # Previous session invalidated
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    # Single-use reset token cannot be replayed
    assert client.post("/api/v1/auth/reset-password", json={"token": reset_token, "new_password": "another-password-789"}).status_code == 400
    # New password works
    assert client.post("/api/v1/auth/login", json={"email": body["email"], "password": "brand-new-password-456"}).status_code == 200


def test_logout_all_and_suspended_account_denial(client):
    from db import User, get_db
    from main import app
    from sqlalchemy import select

    body = {"email": "multi@example.com", "password": "long-test-password"}
    t1 = client.post("/api/v1/auth/register", json=body).json()["access_token"]
    t2 = client.post("/api/v1/auth/login", json=body).json()["access_token"]

    sessions = client.get("/api/v1/auth/sessions", headers={"Authorization": "Bearer " + t2}).json()
    assert len(sessions) == 2

    assert client.post("/api/v1/auth/logout-all", headers={"Authorization": "Bearer " + t1}).status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + t1}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + t2}).status_code == 401

    t3 = client.post("/api/v1/auth/login", json=body).json()["access_token"]
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        user = db.scalar(select(User).where(User.email == "multi@example.com"))
        user.is_active = False
        db.commit()
    finally:
        gen.close()

    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + t3}).status_code == 401
    assert client.post("/api/v1/auth/login", json=body).status_code == 403
