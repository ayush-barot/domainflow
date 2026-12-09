from datetime import datetime, timedelta, timezone
import io
from pathlib import Path
import sys

import httpx
from sqlalchemy import select

from db import ApiKey, User, get_db
from main import app
from test_auth import client
from test_domains import account


def test_persistent_notifications_and_activity_history(client):
    alice = account(client, "notify-alice@example.com")
    bob = account(client, "notify-bob@example.com")

    # Reserve domain and save DNS record -> generates activity + notifications
    dom = client.post("/api/v1/domains", json={"name": "notify-site"}, headers=alice).json()
    did = dom["id"]
    client.put(f"/api/v1/domains/{did}/dns/records", json={"type": "A", "value": "8.8.8.8", "ttl": 300}, headers=alice)

    # Bob cannot read Alice's notifications or activity
    alice_notifs = client.get("/api/v1/notifications", headers=alice).json()
    assert alice_notifs["unread_count"] == 2
    assert len(alice_notifs["items"]) == 2
    first_id = alice_notifs["items"][0]["id"]

    bob_notifs = client.get("/api/v1/notifications", headers=bob).json()
    assert bob_notifs["unread_count"] == 0
    assert bob_notifs["items"] == []
    assert client.post(f"/api/v1/notifications/{first_id}/read", headers=bob).status_code == 404

    # Mark single notification read, verify unread_only filter, then mark all read
    assert client.post(f"/api/v1/notifications/{first_id}/read", headers=alice).json()["read"] is True
    unread = client.get("/api/v1/notifications?unread_only=true", headers=alice).json()
    assert unread["unread_count"] == 1 and len(unread["items"]) == 1
    assert client.post("/api/v1/notifications/read-all", headers=alice).json()["marked_read"] == 1
    assert client.get("/api/v1/notifications", headers=alice).json()["unread_count"] == 0

    # Activity history filter
    all_act = client.get("/api/v1/activity", headers=alice).json()
    assert len(all_act) == 2
    dns_act = client.get("/api/v1/activity?category=dns", headers=alice).json()
    assert len(dns_act) == 1 and dns_act[0]["action"] == "dns.created"
    assert client.get("/api/v1/activity", headers=bob).json() == []


def test_developer_api_keys_scopes_security_boundaries_and_rate_limit(client):
    alice = account(client, "dev-alice@example.com")
    bob = account(client, "dev-bob@example.com")

    # Make Alice admin in DB to verify API key STILL cannot access admin routes
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        alice_user = db.scalar(select(User).where(User.email == "dev-alice@example.com"))
        alice_user.is_admin = True
        db.commit()
    finally:
        gen.close()

    # Create read-only key
    created = client.post(
        "/api/v1/developer/keys",
        json={"name": "ReadOnly", "scopes": ["domains:read", "dns:read", "tools:read"], "expires_in_days": 30},
        headers=alice,
    )
    assert created.status_code == 201
    raw_key = created.json()["api_key"]
    key_id = created.json()["id"]
    assert raw_key.startswith("nxk_")

    # List keys never exposes plaintext secret; DB stores digest only
    listed = client.get("/api/v1/developer/keys", headers=alice).json()
    assert "api_key" not in listed[0]
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        db_key = db.get(ApiKey, key_id)
        assert db_key.key_hash != raw_key and len(db_key.key_hash) == 64
    finally:
        gen.close()

    key_headers = {"X-API-Key": raw_key}

    # Security boundaries: API key cannot access JWT-only, admin, or billing routes
    assert client.get("/api/v1/admin/stats", headers={"Authorization": "Bearer " + raw_key}).status_code == 401
    assert client.get("/api/v1/admin/stats", headers=key_headers).status_code == 401
    assert client.get("/api/v1/billing/subscription", headers=key_headers).status_code == 401
    assert client.get("/api/v1/developer/keys", headers=key_headers).status_code == 401
    assert client.post("/api/v1/auth/change-password", json={}, headers=key_headers).status_code == 401

    # Whoami + availability
    who = client.get("/api/v1/dev/whoami", headers=key_headers)
    assert who.status_code == 200 and who.json()["admin_access"] is False
    assert client.get("/api/v1/dev/availability?name=dev-check", headers=key_headers).json()["available"] is True

    # Missing write scope denied with 403
    assert client.post("/api/v1/dev/domains", json={"name": "dev-site"}, headers=key_headers).status_code == 403

    # Bob's domain cannot be accessed by Alice's key
    bob_dom = client.post("/api/v1/domains", json={"name": "bob-dev-site"}, headers=bob).json()
    assert client.get(f"/api/v1/dev/domains/{bob_dom['id']}/dns", headers=key_headers).status_code == 404

    # Usage tracking updated
    meta = client.get("/api/v1/developer/keys", headers=alice).json()[0]
    assert meta["usage_count"] >= 3 and meta["last_used_at"] is not None

    # Create full-scope key and verify domain + DNS operations + rate limit + revocation
    full_res = client.post(
        "/api/v1/developer/keys",
        json={"name": "Automation", "scopes": ["domains:read", "domains:write", "dns:read", "dns:write", "tools:read"]},
        headers=alice,
    ).json()
    full_headers = {"X-API-Key": full_res["api_key"]}
    dom = client.post("/api/v1/dev/domains", json={"name": "api-site"}, headers=full_headers)
    assert dom.status_code == 201
    did = dom.json()["id"]
    rec = client.post(f"/api/v1/dev/domains/{did}/dns", json={"type": "A", "value": "8.8.8.8", "ttl": 300}, headers=full_headers)
    assert rec.status_code == 201
    assert len(client.get(f"/api/v1/dev/domains/{did}/dns", headers=full_headers).json()) == 1

    # Per-key rate limit (60 / min)
    for _ in range(57):
        assert client.get("/api/v1/dev/whoami", headers=full_headers).status_code == 200
    assert client.get("/api/v1/dev/whoami", headers=full_headers).status_code == 429

    # Revoke first key -> immediately rejected with 401
    assert client.delete(f"/api/v1/developer/keys/{key_id}", headers=alice).status_code == 204
    assert client.get("/api/v1/dev/whoami", headers=key_headers).status_code == 401

    # Expired key rejected with 401
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        db_full = db.get(ApiKey, full_res["id"])
        db_full.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    finally:
        gen.close()
    assert client.get("/api/v1/dev/whoami", headers=full_headers).status_code == 401


def test_developer_cli_end_to_end(client):
    cli_dir = Path(__file__).resolve().parents[1] / "cli"
    if str(cli_dir) not in sys.path:
        sys.path.insert(0, str(cli_dir))
    import nexora_cli

    class TestClientTransport(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            res = client.request(
                request.method,
                str(request.url.raw_path.decode("utf-8")),
                headers=dict(request.headers),
                content=request.content,
            )
            return httpx.Response(res.status_code, headers=res.headers, content=res.content)

    owner = account(client, "cli-user@example.com")
    key_payload = client.post(
        "/api/v1/developer/keys",
        json={"name": "CLI Key", "scopes": ["domains:read", "domains:write", "dns:read", "dns:write", "tools:read"]},
        headers=owner,
    ).json()
    raw_key = key_payload["api_key"]
    transport = TestClientTransport()

    out = io.StringIO()
    err = io.StringIO()
    assert nexora_cli.run_cli(["--url", "http://test", "--api-key", raw_key, "--json", "whoami"], transport, out, err) == 0
    assert "cli-user@example.com" in out.getvalue()

    out = io.StringIO()
    assert nexora_cli.run_cli(["--url", "http://test", "--api-key", raw_key, "--json", "check", "cli-app"], transport, out, err) == 0
    assert '"available": true' in out.getvalue()

    out = io.StringIO()
    assert nexora_cli.run_cli(["--url", "http://test", "--api-key", raw_key, "--json", "domains", "reserve", "cli-app"], transport, out, err) == 0
    assert '"name": "cli-app"' in out.getvalue()

    out = io.StringIO()
    assert nexora_cli.run_cli(["--url", "http://test", "--api-key", raw_key, "--json", "domains", "list"], transport, out, err) == 0
    assert '"cli-app"' in out.getvalue()

    out = io.StringIO()
    assert nexora_cli.run_cli(["--url", "http://test", "--api-key", raw_key, "--json", "dns", "add", "1", "--type", "A", "--value", "8.8.8.8", "--ttl", "300"], transport, out, err) == 0
    assert '"8.8.8.8"' in out.getvalue()

    # Error exit code on invalid API key
    err = io.StringIO()
    assert nexora_cli.run_cli(["--url", "http://test", "--api-key", "nxk_invalid", "whoami"], transport, io.StringIO(), err) == 1
    assert "HTTP 401" in err.getvalue()
