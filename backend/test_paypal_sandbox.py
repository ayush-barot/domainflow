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


def test_plan_price_verification():
    from paypal_sandbox import verify_sandbox_plan
    env = {"PAYPAL_MODE":"sandbox","PAYPAL_CLIENT_ID":"test-id","PAYPAL_CLIENT_SECRET":"test-secret"}
    plan = {"id":"P-TEST123","status":"ACTIVE","billing_cycles":[{"tenure_type":"REGULAR","total_cycles":0,
            "frequency":{"interval_unit":"MONTH","interval_count":1},
            "pricing_scheme":{"fixed_price":{"currency_code":"USD","value":"4.99"}}}]}
    def handler(req):
        if req.url.path == "/v1/oauth2/token":
            return httpx.Response(200,json={"access_token":"test-token"})
        assert req.headers["Authorization"] == "Bearer test-token"
        return httpx.Response(200,json=plan)
    transport = httpx.MockTransport(handler)
    assert verify_sandbox_plan("P-TEST123",499,env,transport)["amount_cents"] == 499
    with pytest.raises(ValueError):
        verify_sandbox_plan("P-TEST123",1499,env,transport)

def test_plan_status_access(client):
    assert client.get("/api/v1/billing/paypal/plans/status").status_code == 401
    headers = account(client,"paypal-plans@example.com")
    assert client.get("/api/v1/billing/paypal/plans/status",headers=headers).status_code == 403
