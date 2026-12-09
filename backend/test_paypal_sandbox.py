import httpx
import pytest
from paypal_sandbox import sandbox_token
from test_auth import client
from test_domains import account

def test_sandbox_oauth():
    def handler(request):
        assert request.url.host == "api-m.sandbox.paypal.com"
        assert request.url.path == "/v1/oauth2/token"
        assert request.headers["Authorization"].startswith("Basic ")
        assert request.content == b"grant_type=client_credentials"
        return httpx.Response(200, json={"access_token":"test-only-token"})
    env = {"PAYPAL_MODE":"sandbox","PAYPAL_CLIENT_ID":"test-id","PAYPAL_CLIENT_SECRET":"test-secret"}
    assert sandbox_token(env, httpx.MockTransport(handler)) == "test-only-token"
    with pytest.raises(ValueError):
        sandbox_token({**env,"PAYPAL_MODE":"live"}, httpx.MockTransport(handler))
    with pytest.raises(ValueError):
        sandbox_token({"PAYPAL_MODE":"sandbox"}, httpx.MockTransport(handler))

def test_paypal_status_access(client):
    assert client.get("/api/v1/billing/paypal/status").status_code == 401
    headers = account(client, "paypal-user@example.com")
    assert client.get("/api/v1/billing/paypal/status", headers=headers).status_code == 403
