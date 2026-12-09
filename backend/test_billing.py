import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

import billing
from db import BillingRecord, Plan, Subscription, User, get_db
from main import app
from test_auth import client
from test_domains import account


def test_billing_plans_and_disabled_preview_defaults(client):
    plans_res = client.get("/api/v1/billing/plans")
    assert plans_res.status_code == 200
    payload = plans_res.json()
    assert payload["payments_enabled"] is False
    assert payload["provider"] == "disabled"
    assert payload["preview_quota_preserved"] == 5
    codes = {p["code"]: p for p in payload["plans"]}
    assert set(codes) == {"free", "pro", "business"}
    assert codes["free"]["monthly_price_cents"] == 0 and codes["free"]["proposed_domain_quota"] == 1
    assert codes["pro"]["monthly_price_cents"] == 499 and codes["pro"]["proposed_domain_quota"] == 10
    assert codes["business"]["monthly_price_cents"] == 1499 and codes["business"]["proposed_domain_quota"] == 50
    assert all(p["purchasable"] is False for p in payload["plans"])

    assert client.get("/api/v1/billing/subscription").status_code == 401
    assert client.get("/api/v1/billing/history").status_code == 401

    headers = account(client, "billing@example.com")
    client.post("/api/v1/domains", json={"name": "billing-site"}, headers=headers)

    sub = client.get("/api/v1/billing/subscription", headers=headers).json()
    assert sub["plan_code"] == "free"
    assert sub["status"] == "preview_free"
    assert sub["payments_enabled"] is False
    assert sub["effective_domain_quota"] == 5
    assert sub["proposed_domain_quota"] == 1
    assert sub["quota_policy"] == "preview_5_domains_preserved"
    assert sub["domains_used"] == 1
    assert sub["domains_remaining"] == 4

    hist = client.get("/api/v1/billing/history", headers=headers).json()
    assert hist["payments_enabled"] is False
    assert hist["records"] == []


def test_plan_change_cannot_activate_paid_entitlements_when_disabled(client):
    headers = account(client, "upgrade-blocked@example.com")
    for code in ("pro", "business", "free"):
        res = client.post("/api/v1/billing/plan-change", json={"plan_code": code, "action": "upgrade"}, headers=headers)
        assert res.status_code == 503
        assert "disabled" in res.json()["detail"].lower()

    sub = client.get("/api/v1/billing/subscription", headers=headers).json()
    assert sub["plan_code"] == "free"
    assert sub["status"] == "preview_free"
    assert sub["effective_domain_quota"] == 5

    # Webhooks also reject calls when payments are disabled.
    assert client.post("/api/v1/billing/webhook/disabled", content=b"{}").status_code == 503


def test_synthetic_provider_webhook_idempotency_and_lifecycle(client, monkeypatch):
    headers = account(client, "webhook-user@example.com")
    me = client.get("/api/v1/auth/me", headers=headers).json()
    user_id = me["id"]

    class SyntheticProvider:
        name = "synthetic"
        enabled = True

        def create_checkout_session(self, user, plan):
            return {"session_id": f"cs_test_{plan.code}", "url": None, "mode": "synthetic"}

        def verify_and_parse_webhook(self, raw_body: bytes, signature: str | None):
            if signature != "valid-sig":
                raise billing.WebhookVerificationError("Invalid webhook signature")
            data = json.loads(raw_body.decode("utf-8"))
            now = datetime.now(timezone.utc)
            return billing.NormalizedWebhookEvent(
                event_id=data["event_id"],
                event_type=data["event_type"],
                user_id=data["user_id"],
                plan_code=data.get("plan_code"),
                provider_customer_id="cus_test_1",
                provider_subscription_id="sub_test_1",
                provider_invoice_id=data.get("invoice_id"),
                amount_cents=data.get("amount_cents", 0),
                currency="USD",
                description=data.get("description", ""),
                current_period_start=now,
                current_period_end=now + timedelta(days=30),
            )

    monkeypatch.setattr(billing, "get_payment_provider", lambda: SyntheticProvider())

    # Invalid signature rejected
    bad_sig = client.post(
        "/api/v1/billing/webhook/synthetic",
        content=b"{}",
        headers={"X-Billing-Signature": "wrong"},
    )
    assert bad_sig.status_code == 400

    # Wrong provider path rejected
    wrong_provider = client.post("/api/v1/billing/webhook/stripe", content=b"{}", headers={"X-Billing-Signature": "valid-sig"})
    assert wrong_provider.status_code == 404

    # Checkout session request still does not directly activate paid plan
    checkout = client.post("/api/v1/billing/plan-change", json={"plan_code": "pro", "action": "upgrade"}, headers=headers)
    assert checkout.status_code == 200
    assert checkout.json()["status"] == "checkout_required"
    assert client.get("/api/v1/billing/subscription", headers=headers).json()["plan_code"] == "free"

    # Verified webhook activates subscription
    act_body = json.dumps({"event_id": "evt_1", "event_type": "subscription.activated", "user_id": user_id, "plan_code": "pro"}).encode()
    act_res = client.post("/api/v1/billing/webhook/synthetic", content=act_body, headers={"X-Billing-Signature": "valid-sig"})
    assert act_res.status_code == 200
    assert act_res.json()["status"] == "processed"
    assert act_res.json()["subscription_status"] == "active"

    # Enforce plan quotas via opt-in flag
    monkeypatch.setenv("BILLING_ENFORCE_PLAN_QUOTAS", "true")
    sub = client.get("/api/v1/billing/subscription", headers=headers).json()
    assert sub["plan_code"] == "pro"
    assert sub["effective_domain_quota"] == 10

    # Invoice paid + idempotent duplicate replay
    inv_body = json.dumps(
        {
            "event_id": "evt_2",
            "event_type": "invoice.paid",
            "user_id": user_id,
            "plan_code": "pro",
            "invoice_id": "in_test_1",
            "amount_cents": 499,
            "description": "Pro monthly invoice",
        }
    ).encode()
    assert client.post("/api/v1/billing/webhook/synthetic", content=inv_body, headers={"X-Billing-Signature": "valid-sig"}).json()["status"] == "processed"
    assert client.post("/api/v1/billing/webhook/synthetic", content=inv_body, headers={"X-Billing-Signature": "valid-sig"}).json()["status"] == "duplicate_ignored"

    history = client.get("/api/v1/billing/history", headers=headers).json()["records"]
    assert len(history) == 1
    assert history[0]["amount_cents"] == 499
    assert history[0]["status"] == "paid"

    # Cancel lifecycle
    cancel_body = json.dumps({"event_id": "evt_3", "event_type": "subscription.canceled", "user_id": user_id}).encode()
    assert client.post("/api/v1/billing/webhook/synthetic", content=cancel_body, headers={"X-Billing-Signature": "valid-sig"}).json()["subscription_status"] == "canceled"
    sub_after = client.get("/api/v1/billing/subscription", headers=headers).json()
    assert sub_after["status"] == "canceled"
    assert sub_after["effective_domain_quota"] == 5
