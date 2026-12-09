import json
import httpx
import pytest
from dns import RecordRequest, build_rrset, PowerDNSClient
from test_auth import client
from test_domains import account

def test_adapter():
    def handler(request):
        assert request.method == "PATCH"
        assert request.url.path == "/api/v1/servers/localhost/zones/domainflow.test."
        assert request.headers["X-API-Key"] == "test-key"
        rr = json.loads(request.content)["rrsets"][0]
        assert rr["name"] == "portfolio.domainflow.test."
        assert rr["records"][0]["content"] == "8.8.8.8"
        return httpx.Response(204)
    adapter = PowerDNSClient("http://localhost:8081", "test-key", "domainflow.test", httpx.MockTransport(handler))
    try:
        adapter.replace("portfolio", RecordRequest(type="A", value="8.8.8.8"))
    finally:
        adapter.close()

@pytest.mark.parametrize("kind,value", [
    ("A","127.0.0.1"),
    ("AAAA","8.8.8.8"),
    ("CNAME","portfolio.domainflow.test"),
    ("TXT","bad\nvalue"),
    ("MX","bad-mx"),
    ("MX","70000 mail.example.org"),
    ("CAA","300 issue letsencrypt.org"),
    ("CAA","0 unknown letsencrypt.org"),
    ("SRV","10 5 badport target.example.org"),
])
def test_invalid_records(kind, value):
    with pytest.raises(ValueError):
        build_rrset("portfolio", "domainflow.test", RecordRequest(type=kind, value=value))


def test_mx_caa_srv_rrset_formatting():
    mx = build_rrset("portfolio", "domainflow.test", RecordRequest(type="MX", value="10 mail.example.org"))
    assert mx["records"][0]["content"] == "10 mail.example.org."
    caa = build_rrset("portfolio", "domainflow.test", RecordRequest(type="CAA", value="0 issue letsencrypt.org"))
    assert caa["records"][0]["content"] == '0 issue "letsencrypt.org"'
    srv = build_rrset("portfolio", "domainflow.test", RecordRequest(type="SRV", value="10 5 443 svc.example.org"))
    assert srv["records"][0]["content"] == "10 5 443 svc.example.org."

def test_preview_ownership(client, monkeypatch):
    monkeypatch.setenv("DNS_PARENT_ZONE", "domainflow.test")
    owner = account(client, "owner@example.com")
    other = account(client, "other@example.com")
    domain = client.post("/api/v1/domains", json={"name":"portfolio"}, headers=owner).json()
    url = "/api/v1/domains/" + str(domain["id"]) + "/dns/preview"
    body = {"type":"CNAME","value":"example.org"}
    assert client.post(url, json=body, headers=other).status_code == 404
    result = client.post(url, json=body, headers=owner)
    assert result.status_code == 200
    assert result.json()["applied"] is False
    assert result.json()["rrset"]["records"][0]["content"] == "example.org."
