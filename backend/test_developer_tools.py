from test_auth import client
from test_domains import account
from db import DNSRecord, get_db
from main import app
from sqlalchemy import select


def test_name_generator_styles_limits_and_availability(client):
    owner = account(client, "namer@example.com")
    taken = client.post("/api/v1/domains", json={"name": "acme"}, headers=owner)
    assert taken.status_code == 201

    for style in ("modern", "professional", "minimal", "startup", "developer", "creative"):
        res = client.post("/api/v1/tools/names", json={"keywords": "acme cloud", "style": style, "max_length": 18})
        assert res.status_code == 200
        body = res.json()
        assert body["method"] == "rule_based"
        assert body["scope"] == "local_registry"
        assert len(body["suggestions"]) <= 16
        assert all(len(item["name"]) <= 18 for item in body["suggestions"])

    acme_check = client.post("/api/v1/tools/names", json={"keywords": "acme", "style": "modern", "max_length": 24}).json()
    by_name = {item["name"]: item["available"] for item in acme_check["suggestions"]}
    assert by_name["acme"] is False
    assert "admin" not in by_name


def test_dns_health_ownership_and_stored_checks(client):
    owner = account(client, "health-owner@example.com")
    other = account(client, "health-other@example.com")
    domain = client.post("/api/v1/domains", json={"name": "health-site"}, headers=owner).json()
    did = domain["id"]

    assert client.get(f"/api/v1/tools/dns-health/{did}").status_code == 401
    assert client.get(f"/api/v1/tools/dns-health/{did}", headers=other).status_code == 404

    empty = client.get(f"/api/v1/tools/dns-health/{did}", headers=owner)
    assert empty.status_code == 200
    assert empty.json()["public_resolution"] == "not_checked"
    assert empty.json()["tls"] == "not_checked"
    assert empty.json()["connectivity"] == "not_checked"
    assert empty.json()["conflict"] is False
    assert any("Add a hosting record" in r for r in empty.json()["recommendations"])

    assert client.put(f"/api/v1/domains/{did}/dns/records", json={"type": "A", "value": "8.8.8.8", "ttl": 300}, headers=owner).status_code == 200
    healthy = client.get(f"/api/v1/tools/dns-health/{did}", headers=owner).json()
    assert len(healthy["checks"]) == 1
    assert healthy["checks"][0]["type"] == "A"
    assert healthy["checks"][0]["value"] == "8.8.8.8"
    assert healthy["checks"][0]["valid"] is True
    assert healthy["checks"][0]["status"] == "pending_sync"
    assert any("Operator synchronization" in r for r in healthy["recommendations"])

    # Simulate legacy/corrupted CNAME coexistence directly in DB to verify conflict diagnostics.
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        db.add(DNSRecord(domain_id=did, kind="CNAME", value="example.org", ttl=300, dirty=True, deleted=False))
        db.commit()
    finally:
        gen.close()

    conflicted = client.get(f"/api/v1/tools/dns-health/{did}", headers=owner).json()
    assert conflicted["conflict"] is True
    assert any("Remove conflicting records" in r for r in conflicted["recommendations"])


def test_workspace_summary_owner_scoped(client):
    assert client.get("/api/v1/tools/workspace-summary").status_code == 401
    alice = account(client, "alice@example.com")
    bob = account(client, "bob@example.com")

    d1 = client.post("/api/v1/domains", json={"name": "alice-one"}, headers=alice).json()
    d2 = client.post("/api/v1/domains", json={"name": "alice-two"}, headers=alice).json()
    client.post("/api/v1/domains", json={"name": "bob-one"}, headers=bob)

    client.put(f"/api/v1/domains/{d1['id']}/dns/records", json={"type": "A", "value": "8.8.8.8", "ttl": 300}, headers=alice)
    client.put(f"/api/v1/domains/{d2['id']}/dns/records", json={"type": "TXT", "value": "v=spf1 -all", "ttl": 300}, headers=alice)
    client.delete(f"/api/v1/domains/{d2['id']}/dns/records/TXT", headers=alice)

    summary = client.get("/api/v1/tools/workspace-summary", headers=alice).json()
    assert summary["reservations"] == 2
    assert summary["quota"] == 5
    assert summary["remaining"] == 3
    assert summary["configured_domains"] == 1
    assert summary["pending_changes"] == 2
    assert summary["pending_deletions"] == 1
    assert summary["record_types"] == {"A": 1, "AAAA": 0, "CNAME": 0, "TXT": 0, "MX": 0, "CAA": 0, "SRV": 0}
    assert {r["name"] for r in summary["recent_reservations"]} == {"alice-one", "alice-two"}
    assert summary["public_dns_verified"] is False


def test_ssrf_validation_and_hosting_template_preview(client):
    import pytest
    import developer_tools as dt

    for unsafe in ("127.0.0.1", "10.0.0.5", "172.16.0.1", "192.168.1.1", "169.254.169.254", "::1", "100.64.0.1", "::ffff:127.0.0.1"):
        with pytest.raises(dt.SSRFError):
            dt.validate_public_ip(unsafe)

    assert str(dt.validate_public_ip("93.184.216.34")) == "93.184.216.34"

    # DNS rebinding defense: hostname resolving to loopback/metadata IP is blocked
    def fake_rebinding_resolver(host, port, type=None):
        return [(None, None, None, None, ("169.254.169.254", 443))]

    with pytest.raises(dt.SSRFError):
        dt.resolve_and_validate_host("rebind.example.org", resolver=fake_rebinding_resolver)

    with pytest.raises(dt.SSRFError):
        dt.validate_safe_https_url("http://example.org/")

    owner = account(client, "tools-owner@example.com")
    dom = client.post("/api/v1/domains", json={"name": "tool-site"}, headers=owner).json()
    did = dom["id"]

    # Diagnostics probe blocks unsafe URLs and stays disabled by default
    assert client.post(
        "/api/v1/tools/diagnostics/probe",
        json={"domain_id": did, "target_url": "http://169.254.169.254/latest/meta-data"},
        headers=owner,
    ).status_code == 422

    # Hosting templates & preview
    tpls = client.get("/api/v1/tools/hosting-templates").json()
    assert {p["id"] for p in tpls["providers"]} == {"vercel", "netlify", "github_pages", "render"}
    bad_netlify = client.post(
        "/api/v1/tools/hosting-templates/preview",
        json={"provider": "netlify", "domain_id": did, "target": "wrong.example.com"},
        headers=owner,
    )
    assert bad_netlify.status_code == 422
    good_netlify = client.post(
        "/api/v1/tools/hosting-templates/preview",
        json={"provider": "netlify", "domain_id": did, "target": "my-site.netlify.app"},
        headers=owner,
    )
    assert good_netlify.status_code == 200
    assert good_netlify.json()["rrset"]["records"][0]["content"] == "my-site.netlify.app."
    assert good_netlify.json()["verification"] == "not_verified"
