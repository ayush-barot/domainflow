"""Sandbox-only PayPal connectivity. No payment or entitlement mutation."""
import os
import httpx
from fastapi import APIRouter, Depends, HTTPException
from auth import current_user
from db import User

router = APIRouter(prefix="/api/v1/billing/paypal", tags=["paypal sandbox"])
BASE = "https://api-m.sandbox.paypal.com"

def sandbox_token(env=None, transport=None):
    env = os.environ if env is None else env
    if env.get("PAYPAL_MODE") != "sandbox":
        raise ValueError("PayPal sandbox is not configured")
    client_id = env.get("PAYPAL_CLIENT_ID")
    secret = env.get("PAYPAL_CLIENT_SECRET")
    if not client_id or not secret:
        raise ValueError("PayPal sandbox credentials missing")
    with httpx.Client(base_url=BASE, timeout=10, follow_redirects=False,
                      trust_env=False, transport=transport) as client:
        response = client.post("/v1/oauth2/token", auth=(client_id, secret),
                               data={"grant_type": "client_credentials"})
        response.raise_for_status()
        result = response.json()
        token = result.get("access_token")
        if not isinstance(token, str) or not token:
            raise ValueError("PayPal token response invalid")
        return token

@router.get("/status")
def status(user: User = Depends(current_user)):
    # Only an authenticated administrator may initiate the external connection check.
    if not user.is_admin:
        raise HTTPException(403, "Administrator access required")
    try:
        sandbox_token()
    except ValueError:
        raise HTTPException(503, "PayPal sandbox configuration unavailable")
    except (httpx.HTTPError, TypeError):
        raise HTTPException(502, "PayPal sandbox connectivity check failed")
    return {"provider": "paypal", "mode": "sandbox", "connected": True,
            "payments_enabled": False}


def verify_sandbox_plan(plan_id, cents, env=None, transport=None):
    import re
    from decimal import Decimal
    if not re.fullmatch(r"P-[A-Z0-9]+", plan_id):
        raise ValueError("Invalid PayPal plan ID")
    token = sandbox_token(env, transport)
    with httpx.Client(base_url=BASE, timeout=10, follow_redirects=False,
                      trust_env=False, transport=transport) as client:
        response = client.get("/v1/billing/plans/" + plan_id,
                              headers={"Authorization": "Bearer " + token})
        response.raise_for_status()
        plan = response.json()
    cycles = plan.get("billing_cycles", [])
    if plan.get("id") != plan_id or plan.get("status") != "ACTIVE" or len(cycles) != 1:
        raise ValueError("PayPal plan must be active with one billing cycle")
    cycle = cycles[0]
    price = cycle.get("pricing_scheme", {}).get("fixed_price", {})
    frequency = cycle.get("frequency", {})
    prefs = plan.get("payment_preferences", {})
    if (cycle.get("tenure_type") != "REGULAR" or cycle.get("total_cycles") != 0
        or frequency.get("interval_unit") != "MONTH" or frequency.get("interval_count") != 1
        or price.get("currency_code") != "USD" or Decimal(str(price.get("value", "-1"))) != Decimal(cents) / 100
        or Decimal(str(prefs.get("setup_fee", {}).get("value", "0"))) != 0
        or Decimal(str(plan.get("taxes", {}).get("percentage", "0"))) != 0):
        raise ValueError("PayPal plan pricing or billing cycle mismatch")
    return {"id": plan_id, "amount_cents": cents, "currency": "USD", "interval": "month"}

@router.get("/plans/status")
def plan_status(user: User = Depends(current_user)):
    if not user.is_admin:
        raise HTTPException(403, "Administrator access required")
    results = {}
    for code, cents in (("pro", 499), ("business", 1499)):
        plan_id = os.getenv("PAYPAL_" + code.upper() + "_PLAN_ID", "")
        if not plan_id:
            results[code] = {"configured": False}
            continue
        try:
            results[code] = {"configured": True, "verified": True, **verify_sandbox_plan(plan_id, cents)}
        except Exception:
            results[code] = {"configured": True, "verified": False}
    return {"mode": "sandbox", "payments_enabled": False, "plans": results}


# Operator-only checkout smoke test. Never changes local entitlements.
from typing import Literal
from pydantic import BaseModel
from uuid import UUID
from urllib.parse import urlsplit

class SandboxCheckoutRequest(BaseModel):
    plan_code: Literal["pro", "business"]
    request_id: UUID

def create_sandbox_checkout(plan_code, request_id, env=None, transport=None):
    env = os.environ if env is None else env
    if env.get("PAYPAL_CHECKOUT_TEST") != "true":
        raise ValueError("Sandbox checkout test disabled")
    cents = {"pro": 499, "business": 1499}[plan_code]
    plan_id = env.get("PAYPAL_" + plan_code.upper() + "_PLAN_ID", "")
    verify_sandbox_plan(plan_id, cents, env, transport)
    token = sandbox_token(env, transport)
    origin = "https://nexora-ayush-preview.vercel.app/admin"
    with httpx.Client(base_url=BASE, timeout=10, follow_redirects=False,
                      trust_env=False, transport=transport) as client:
        response = client.post("/v1/billing/subscriptions",
            headers={"Authorization": "Bearer " + token,
                     "PayPal-Request-Id": str(request_id)},
            json={"plan_id": plan_id, "quantity": "1",
                  "application_context": {"brand_name": "Nexora Sandbox",
                      "shipping_preference": "NO_SHIPPING", "user_action": "SUBSCRIBE_NOW",
                      "return_url": origin + "?paypal_test=returned", "cancel_url": origin + "?paypal_test=cancelled"}})
        response.raise_for_status()
        result = response.json()
    import re
    if not re.fullmatch(r"I-[A-Z0-9]+", result.get("id", "")) or result.get("status") != "APPROVAL_PENDING":
        raise ValueError("Unexpected sandbox subscription response")
    for link in result.get("links", []):
        if link.get("rel") == "approve":
            url = urlsplit(link.get("href", ""))
            if url.scheme == "https" and url.netloc in ("www.sandbox.paypal.com", "sandbox.paypal.com"):
                return {"subscription_id": result["id"], "approval_url": link["href"], "status": "APPROVAL_PENDING", "payments_enabled": False}
    raise ValueError("Sandbox approval link unavailable")

@router.post("/checkout-test")
def checkout_test(body: SandboxCheckoutRequest, user: User = Depends(current_user)):
    if not user.is_admin:
        raise HTTPException(403, "Administrator access required")
    try:
        return create_sandbox_checkout(body.plan_code, body.request_id)
    except (ValueError, httpx.HTTPError, TypeError, KeyError):
        raise HTTPException(503, "Sandbox checkout test unavailable")
