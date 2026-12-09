# Nexora (upgrade preview)

**Build beyond boundaries.**

A full-stack domain reservation, DNS configuration, developer API, and SaaS platform with secure accounts, an administrator console, and optional self-hosting.

[Live demo](https://domainflow-ruddy.vercel.app) · [Admin console](https://domainflow-ruddy.vercel.app/admin) · [CI results](https://github.com/ayush-barot/domainflow/actions) · [API reference](docs/NEXORA_API.md) · [CLI guide](docs/CLI.md)

> **Brand note:** Nexora is a working development name; commercial clearance is pending. Existing production infrastructure identifiers and URLs (`domainflow`) remain preserved for compatibility.

> **Project status:** Upgrade branch `nexora-upgrade` verified locally. Internal reservations, multi-record DNS desired-state management, persistent notifications, activity history, scoped developer API/CLI, and billing foundations (with payments disabled) are implemented. Public DNS publishing and live payment collection remain disabled pending external infrastructure and owner approval.

![Nexora landing page](docs/screenshots/landing.png)

## Key features

- **Domain registry:** Debounced availability checks, unique name reservations, ownership controls, search/sorting/pagination, and preserved five-domain preview quota.
- **DNS management:** Unified editor and preview for `A`, `AAAA`, `CNAME`, `TXT`, `MX`, `CAA`, and `SRV` records, multi-value RRset semantics, configuration change history, sync error/retry tracking, and PowerDNS reconciliation with drift detection.
- **Account security:** Argon2 password hashing, short-lived JWTs + `HttpOnly` rotating refresh sessions, logout/logout-all revocation, password change/reset session invalidation, and provider-independent email verification/recovery architecture.
- **Admin console (`/admin`):** User details, role/status filters, account suspension/activation with anti-lockout guards, domain moderation, daily/monthly analytics, streaming CSV exports with formula neutralization, abuse moderation, and audit logs with independent pagination.
- **Developer tools & API:** Rule-based six-style name generator, SSRF-safe diagnostics architecture, hosting guides (Vercel, Netlify, GitHub Pages, Render), persistent notifications, activity history, scoped `X-API-Key` developer API (`/api/v1/dev/*`), and `cli/nexora_cli.py`.
- **Commercial foundations:** `plans`, `subscriptions`, `billing_records`, and idempotent `billing_webhook_events` with `DisabledPaymentProvider` (`BILLING_PROVIDER=disabled`) and preserved preview quotas.
- **Deployment:** Hosted on Vercel and Neon PostgreSQL, with Docker Compose and Nginx templates for independent self-hosting.

## Architecture

```mermaid
flowchart LR
    U[Browser / CLI] --> F[React / TypeScript]
    F --> A[FastAPI]
    A --> DB[(Neon PostgreSQL)]
    A -. Operator reconciliation .-> P[PowerDNS]
    P -. Pending delegation .-> Z[Parent DNS zone]
```

The frontend and CLI communicate with authenticated REST APIs. PostgreSQL stores users, sessions, reservations, DNS configurations and history, notifications, activity, API key digests, billing foundations, abuse reports, and audit events.

## Domain and DNS workflow

```mermaid
flowchart LR
    A[Check availability] --> B[Reserve name]
    B --> C[Configure DNS]
    C --> D[(Save pending RRset)]
    D -. Future publication .-> E[Authoritative DNS]
```

Reservations are internal, not purchased or publicly registered domains. DNS changes are ownership-checked and stored for operator reconciliation. CNAME conflict checks, multi-value RRset validation, and TTL rules prevent invalid configurations.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, CSS |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy |
| Database | PostgreSQL, Neon |
| Security | JWT, Argon2, HttpOnly refresh rotation, API key SHA-256 digests, trusted proxies, distributed rate limiter |
| DNS adapter | PowerDNS HTTP API (operator-only, disabled by default) |
| Testing | Pytest, Playwright Chromium |
| Infrastructure | Vercel, Docker Compose, Nginx, GitHub Actions |

## Screenshots

<!-- screenshot-gallery-start -->

| User workspace | DNS manager |
| --- | --- |
| ![User workspace](docs/screenshots/workspace.png) | ![DNS manager](docs/screenshots/dns-manager.png) |
| **Admin console** | **Developer API & CLI** |
| ![Admin console](docs/screenshots/admin.png) | ![Developer tools](docs/screenshots/developer-tools.png) |
| **Billing foundations** | **Mobile layout** |
| ![Billing dashboard](docs/screenshots/billing.png) | ![Mobile layout](docs/screenshots/mobile.png) |

<!-- screenshot-gallery-end -->

Additional verified captures in `docs/screenshots/`: [register.png](docs/screenshots/register.png), [login.png](docs/screenshots/login.png), [domain-management.png](docs/screenshots/domain-management.png), [name-generator.png](docs/screenshots/name-generator.png), [dns-health.png](docs/screenshots/dns-health.png), and [pricing.png](docs/screenshots/pricing.png). All screenshots were captured from the current running Nexora application using isolated synthetic test accounts.

## Getting started

For local development, use Python 3.11+, Node.js 20+, and PostgreSQL (or SQLite for isolated tests). Configure `.env` from `.env.example` and never commit real credentials.

From the `backend` directory:

```bash
python -m pip install -r requirements.txt
python migrate.py
uvicorn main:app --host 127.0.0.1 --port 8000
```

From the `frontend` directory:

```bash
npm install
npm run dev
```

Alternatively, configure the environment and run `docker compose up --build`. See [deploy/DEPLOYMENT.md](deploy/DEPLOYMENT.md) for complete self-hosting instructions.

## Verification status

See [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) and [deploy/RELEASE_ACCEPTANCE.md](deploy/RELEASE_ACCEPTANCE.md) for exact phase status, local test runs, bundle metrics, and external release blockers before merging `nexora-upgrade` into `main`.

## Documentation

[API reference](docs/NEXORA_API.md) · [Developer CLI](docs/CLI.md) · [Payment integration](docs/PAYMENT_INTEGRATION.md) · [Security & DNS activation](docs/SECURITY_AND_DNS_ACTIVATION.md) · [Technical guide](docs/TECHNICAL_GUIDE.md) · [Deployment](deploy/DEPLOYMENT.md) · [PowerDNS setup](deploy/POWERDNS.md) · [Production checklist](deploy/PRODUCTION_CHECKLIST.md) · [Infrastructure options](deploy/FREE_INFRASTRUCTURE.md) · [Release acceptance](deploy/RELEASE_ACCEPTANCE.md)
