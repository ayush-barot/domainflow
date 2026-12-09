"""Commercial SaaS plan, subscription, entitlement, and disabled payment provider foundations."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from typing import Any, Literal, Protocol

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import current_user
from db import BillingRecord, BillingWebhookEvent, Domain, Plan, Subscription, User, get_db

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])

PREVIEW_QUOTA = 5

DEFAULT_PLANS = (
    {
        "code": "free",
        "name": "Free",
        "monthly_price_cents": 0,
        "currency": "USD",
        "proposed_domain_quota": 1,
        "features": ["Personal projects", "Basic DNS management", "Rule-based name generator"],
    },
    {
        "code": "pro",
        "name": "Pro",
        "monthly_price_cents": 499,
        "currency": "USD",
        "proposed_domain_quota": 10,
        "features": ["Developer projects", "Advanced DNS management", "Priority configuration diagnostics"],
    },
    {
        "code": "business",
        "name": "Business",
        "monthly_price_cents": 1499,
        "currency": "USD",
        "proposed_domain_quota": 50,
        "features": ["Multiple projects", "Team-oriented features", "Extended API rate limits"],
    },
)


class BillingDisabledError(RuntimeError):
    """Raised when live payment operations are requested while payments are disabled."""


class WebhookVerificationError(ValueError):
    """Raised when an incoming payment webhook fails verification or payload parsing."""


@dataclass(frozen=True)
class NormalizedWebhookEvent:
    event_id: str
    event_type: str
    user_id: int
    plan_code: str | None = None
    provider_customer_id: str | None = None
    provider_subscription_id: str | None = None
    provider_invoice_id: str | None = None
    amount_cents: int = 0
    currency: str = "USD"
    description: str = ""
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False


class PaymentProvider(Protocol):
    name: str
    enabled: bool

    def create_checkout_session(self, user: User, plan: Plan) -> dict[str, Any]:
        ...

    def verify_and_parse_webhook(self, raw_body: bytes, signature: str | None) -> NormalizedWebhookEvent:
        ...


class DisabledPaymentProvider:
    """Default no-op provider ensuring payments cannot be simulated or activated prematurely."""

    name = "disabled"
    enabled = False

    def create_checkout_session(self, user: User, plan: Plan) -> dict[str, Any]:
        raise BillingDisabledError(
            "Payment processing is disabled in this preview. Paid subscriptions cannot be activated without a configured payment provider."
        )

    def verify_and_parse_webhook(self, raw_body: bytes, signature: str | None) -> NormalizedWebhookEvent:
        raise BillingDisabledError("Payment webhooks are disabled.")


def get_payment_provider() -> PaymentProvider:
    provider_name = os.getenv("BILLING_PROVIDER", "disabled").strip().lower()
    if provider_name in ("", "disabled", "none"):
        return DisabledPaymentProvider()
    raise BillingDisabledError(f"Payment provider '{provider_name}' is not configured.")


def ensure_default_plans(db: Session) -> list[Plan]:
    existing = {p.code: p for p in db.scalars(select(Plan).order_by(Plan.monthly_price_cents, Plan.id))}
    created = False
    for spec in DEFAULT_PLANS:
        if spec["code"] not in existing:
            plan = Plan(
                code=spec["code"],
                name=spec["name"],
                monthly_price_cents=spec["monthly_price_cents"],
                currency=spec["currency"],
                proposed_domain_quota=spec["proposed_domain_quota"],
                features_json=json.dumps(spec["features"]),
                active=True,
            )
            db.add(plan)
            created = True
    if created:
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
    return list(db.scalars(select(Plan).where(Plan.active.is_(True)).order_by(Plan.monthly_price_cents, Plan.id)))


def serialize_plan(plan: Plan) -> dict[str, Any]:
    try:
        features = json.loads(plan.features_json)
    except (ValueError, TypeError):
        features = []
    return {
        "code": plan.code,
        "name": plan.name,
        "monthly_price_cents": plan.monthly_price_cents,
        "currency": plan.currency,
        "proposed_domain_quota": plan.proposed_domain_quota,
        "features": features,
        "purchasable": False if not get_payment_provider_safe_enabled() else True,
    }


def get_payment_provider_safe_enabled() -> bool:
    try:
        return get_payment_provider().enabled
    except BillingDisabledError:
        return False


def get_or_init_subscription(db: Session, user: User) -> tuple[Subscription, Plan]:
    plans = {p.code: p for p in ensure_default_plans(db)}
    sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
    if sub is None:
        free_plan = plans["free"]
        sub = Subscription(
            user_id=user.id,
            plan_id=free_plan.id,
            status="preview_free",
            provider="disabled",
        )
        db.add(sub)
        try:
            db.commit()
            db.refresh(sub)
        except IntegrityError:
            db.rollback()
            sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
    plan = db.get(Plan, sub.plan_id) or plans["free"]
    return sub, plan


def get_entitlements(db: Session, user: User) -> dict[str, Any]:
    """Compute effective account entitlements while preserving the preview 5-domain quota."""
    sub, plan = get_or_init_subscription(db, user)
    enforce_plan_quotas = os.getenv("BILLING_ENFORCE_PLAN_QUOTAS", "false").strip().lower() == "true"
    if enforce_plan_quotas and sub.status in ("active", "trialing") and plan.code in ("pro", "business"):
        effective_quota = plan.proposed_domain_quota
        quota_policy = "subscription_plan"
    elif enforce_plan_quotas and plan.code == "free":
        effective_quota = plan.proposed_domain_quota
        quota_policy = "free_plan"
    else:
        effective_quota = PREVIEW_QUOTA
        quota_policy = "preview_5_domains_preserved"
    used = db.scalar(select(func.count()).select_from(Domain).where(Domain.owner_id == user.id)) or 0
    return {
        "subscription": sub,
        "plan": plan,
        "effective_domain_quota": effective_quota,
        "proposed_domain_quota": plan.proposed_domain_quota,
        "quota_policy": quota_policy,
        "domains_used": int(used),
        "domains_remaining": max(0, effective_quota - int(used)),
    }


def serialize_subscription(ent: dict[str, Any]) -> dict[str, Any]:
    sub: Subscription = ent["subscription"]
    plan: Plan = ent["plan"]
    return {
        "plan_code": plan.code,
        "plan_name": plan.name,
        "monthly_price_cents": plan.monthly_price_cents,
        "currency": plan.currency,
        "status": sub.status,
        "provider": sub.provider,
        "payments_enabled": get_payment_provider_safe_enabled(),
        "effective_domain_quota": ent["effective_domain_quota"],
        "proposed_domain_quota": ent["proposed_domain_quota"],
        "quota_policy": ent["quota_policy"],
        "domains_used": ent["domains_used"],
        "domains_remaining": ent["domains_remaining"],
        "cancel_at_period_end": sub.cancel_at_period_end,
        "current_period_start": sub.current_period_start,
        "current_period_end": sub.current_period_end,
    }


class PlanChangeRequest(BaseModel):
    plan_code: Literal["free", "pro", "business"]
    action: Literal["upgrade", "downgrade", "cancel"] = "upgrade"


@router.get("/plans")
def list_plans(db: Session = Depends(get_db)):
    plans = ensure_default_plans(db)
    enabled = get_payment_provider_safe_enabled()
    return {
        "payments_enabled": enabled,
        "provider": os.getenv("BILLING_PROVIDER", "disabled").strip().lower() or "disabled",
        "preview_quota_preserved": PREVIEW_QUOTA,
        "plans": [serialize_plan(p) for p in plans],
    }


@router.get("/subscription")
def get_subscription(user: User = Depends(current_user), db: Session = Depends(get_db)):
    ent = get_entitlements(db, user)
    return serialize_subscription(ent)


@router.get("/history")
def billing_history(
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(BillingRecord)
            .where(BillingRecord.user_id == user.id)
            .order_by(BillingRecord.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    return {
        "payments_enabled": get_payment_provider_safe_enabled(),
        "records": [
            {
                "id": r.id,
                "plan_code": r.plan_code,
                "amount_cents": r.amount_cents,
                "currency": r.currency,
                "status": r.status,
                "provider": r.provider,
                "description": r.description,
                "created_at": r.created_at,
            }
            for r in rows
        ],
    }


@router.post("/plan-change")
def request_plan_change(body: PlanChangeRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Prepare a plan change via configured provider; never grants paid entitlements directly."""
    plans = {p.code: p for p in ensure_default_plans(db)}
    target = plans.get(body.plan_code)
    if not target:
        raise HTTPException(404, "Plan not found")
    sub, current_plan = get_or_init_subscription(db, user)
    try:
        provider = get_payment_provider()
        session = provider.create_checkout_session(user, target)
    except BillingDisabledError as exc:
        raise HTTPException(503, str(exc))
    return {
        "status": "checkout_required",
        "current_plan": current_plan.code,
        "target_plan": target.code,
        "subscription_status": sub.status,
        "checkout": session,
    }


def apply_webhook_event(db: Session, provider_name: str, event: NormalizedWebhookEvent, raw_body: bytes) -> dict[str, Any]:
    """Idempotently process a verified payment-provider webhook event inside a transaction."""
    existing = db.scalar(select(BillingWebhookEvent).where(BillingWebhookEvent.event_id == event.event_id))
    if existing is not None:
        return {"status": "duplicate_ignored", "event_id": event.event_id}

    user = db.get(User, event.user_id)
    if user is None:
        raise HTTPException(404, "Target account not found")

    plans = {p.code: p for p in ensure_default_plans(db)}
    sub, current_plan = get_or_init_subscription(db, user)
    now = datetime.now(timezone.utc)

    if event.plan_code:
        if event.plan_code not in plans:
            raise HTTPException(422, "Unknown plan code")
        sub.plan_id = plans[event.plan_code].id
        current_plan = plans[event.plan_code]

    if event.provider_customer_id:
        sub.provider_customer_id = event.provider_customer_id
    if event.provider_subscription_id:
        sub.provider_subscription_id = event.provider_subscription_id
    sub.provider = provider_name
    sub.updated_at = now

    if event.event_type in ("subscription.activated", "subscription.updated"):
        sub.status = "active"
        sub.cancel_at_period_end = event.cancel_at_period_end
        if event.current_period_start:
            sub.current_period_start = event.current_period_start
        if event.current_period_end:
            sub.current_period_end = event.current_period_end
    elif event.event_type == "subscription.past_due":
        sub.status = "past_due"
    elif event.event_type == "subscription.canceled":
        sub.status = "canceled"
        sub.cancel_at_period_end = False
    elif event.event_type in ("invoice.paid", "invoice.payment_failed"):
        record_status = "paid" if event.event_type == "invoice.paid" else "failed"
        if event.event_type == "invoice.payment_failed":
            sub.status = "past_due"
        db.add(
            BillingRecord(
                user_id=user.id,
                subscription_id=sub.id,
                plan_code=current_plan.code,
                amount_cents=event.amount_cents,
                currency=event.currency,
                status=record_status,
                provider=provider_name,
                provider_invoice_id=event.provider_invoice_id,
                description=event.description or f"{current_plan.name} subscription ({record_status})",
            )
        )
    else:
        raise HTTPException(422, f"Unsupported webhook event type: {event.event_type}")

    db.add(
        BillingWebhookEvent(
            provider=provider_name,
            event_id=event.event_id,
            event_type=event.event_type,
            payload_hash=hashlib.sha256(raw_body).hexdigest(),
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return {"status": "duplicate_ignored", "event_id": event.event_id}
    return {"status": "processed", "event_id": event.event_id, "subscription_status": sub.status}


@router.post("/webhook/{provider_name}")
async def handle_webhook(provider_name: str, request: Request, db: Session = Depends(get_db)):
    try:
        provider = get_payment_provider()
    except BillingDisabledError as exc:
        raise HTTPException(503, str(exc))
    if provider_name != provider.name:
        raise HTTPException(404, "Unknown or inactive billing provider")
    raw_body = await request.body()
    signature = request.headers.get("X-Billing-Signature") or request.headers.get("Stripe-Signature")
    try:
        event = provider.verify_and_parse_webhook(raw_body, signature)
    except BillingDisabledError as exc:
        raise HTTPException(503, str(exc))
    except WebhookVerificationError as exc:
        raise HTTPException(400, str(exc))
    return apply_webhook_event(db, provider.name, event, raw_body)
