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
