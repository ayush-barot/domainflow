# Nexora Payment Integration Guide (Future Activation)

Billing foundations (`plans`, `subscriptions`, `billing_records`, `billing_webhook_events`, `backend/billing.py`, and `frontend/src/Billing.tsx`) are implemented with payment processing **disabled by default**.

## Current Default Behaviour
- `BILLING_PROVIDER=disabled` (default): `DisabledPaymentProvider` rejects checkout sessions and webhook events with HTTP `503`.
- `BILLING_ENFORCE_PLAN_QUOTAS=false` (default): All accounts retain the 5-domain preview quota (`PREVIEW_QUOTA = 5`) regardless of proposed plan limits (`1`, `10`, `50`).
- Plan selection from the UI never grants paid entitlements directly.

## Steps for Later Real Stripe Activation (Owner Approval Required)
1. Install the official Stripe Python SDK (or implement HMAC-SHA256 `Stripe-Signature` verification using `STRIPE_WEBHOOK_SECRET`) inside a dedicated `StripePaymentProvider` implementing the `PaymentProvider` protocol in `backend/billing.py`.
2. Provision Stripe Products/Prices for `pro` ($4.99/mo) and `business` ($14.99/mo) and store only non-secret price IDs in config and secrets (`STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`) in Vercel / server environment variables — never commit secrets.
3. Implement `create_checkout_session()` to create a Stripe Checkout Session with `client_reference_id=str(user.id)` and return the hosted checkout URL (`checkout.url`) so the frontend redirects to Stripe Checkout.
4. Configure Stripe webhook endpoint `POST /api/v1/billing/webhook/stripe` for:
   - `checkout.session.completed` / `customer.subscription.created` -> `subscription.activated`
   - `customer.subscription.updated` -> `subscription.updated` or `subscription.past_due`
   - `customer.subscription.deleted` -> `subscription.canceled`
   - `invoice.paid` -> `invoice.paid`
   - `invoice.payment_failed` -> `invoice.payment_failed`
5. Verify against Stripe test-mode webhooks in an isolated staging database before setting `BILLING_PROVIDER=stripe` and deciding whether to set `BILLING_ENFORCE_PLAN_QUOTAS=true`.
6. Update `docs/NEXORA_API.md` and `Pricing.tsx` / `Billing.tsx` notices only after live billing is verified.
