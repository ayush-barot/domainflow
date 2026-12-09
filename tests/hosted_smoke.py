"""Explicit opt-in smoke test for the protected hosted staging deployment.

Set DOMAINFLOW_SMOKE_URL and, when protection is enabled,
VERCEL_AUTOMATION_BYPASS_SECRET in the local environment.
Creates one synthetic account and one reserved DNS label in staging.
DNS is never published. The account and pending record remain for inspection.
"""
import json
import os
import secrets
import urllib.request
from urllib.parse import urlsplit

def main():
    base = os.environ["DOMAINFLOW_SMOKE_URL"].rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or not parsed.hostname or not parsed.hostname.endswith(".vercel.app") or parsed.path or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise SystemExit("Supply an HTTPS Vercel staging origin")
    if os.environ.get("DOMAINFLOW_ALLOW_TEST_WRITES") != "true":
        raise SystemExit("Explicitly authorize synthetic staging writes")
    bypass = os.getenv("VERCEL_AUTOMATION_BYPASS_SECRET")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(NoRedirect())
    def call(path, method="GET", body=None, token=None):
        headers = {"Accept": "application/json"}
        if bypass:
            headers["x-vercel-protection-bypass"] = bypass
        if token:
            headers["Authorization"] = "Bearer " + token
        if body is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(base + path, headers=headers, method=method,
            data=json.dumps(body).encode() if body is not None else None)
        with opener.open(req, timeout=45) as res:
            return res.status, json.load(res) if res.status != 204 else None
    assert call("/health")[1]["dns_provisioning"] is False
    suffix = secrets.token_hex(6)
    label = "smoke-" + suffix
    credentials = {"email": label + "@example.com", "password": secrets.token_urlsafe(32)}
    code, result = call("/api/v1/auth/register", "POST", credentials)
    assert code == 201 and result["access_token"]
    code, result = call("/api/v1/auth/login", "POST", credentials)
    assert code == 200
    token = result["access_token"]
    assert call("/api/v1/auth/me", token=token)[1]["email"] == credentials["email"]
    code, domain = call("/api/v1/domains", "POST", {"name": label}, token)
    assert code == 201 and not domain["dns_active"]
    assert call("/api/v1/domains/availability?name=" + label)[1]["available"] is False
    assert any(d["id"] == domain["id"] for d in call("/api/v1/domains", token=token)[1])
    path = "/api/v1/domains/" + str(domain["id"]) + "/dns/records"
    assert call(path, "PUT", {"type":"A","value":"8.8.8.8","ttl":300}, token)[1]["status"] == "pending"
    assert call(path, "PUT", {"type":"A","value":"1.1.1.1","ttl":600}, token)[1]["status"] == "pending"
    assert call(path, token=token)[1][0]["value"] == "1.1.1.1"
    assert call(path + "/A", "DELETE", token=token)[0] == 204
    assert call(path, token=token)[1][0]["deleted"] is True
    print("PASS: hosted registration, login, reservation, record creation, update and deletion request.")
    print("Synthetic staging label retained:", label)
if __name__ == "__main__":
    main()
