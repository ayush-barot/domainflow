# Nexora (upgrade preview)

**Build beyond boundaries.**

A full-stack domain reservation and DNS management platform with secure accounts, an administrator console and optional self-hosting.

[Live demo](https://domainflow-ruddy.vercel.app) · [Admin console](https://domainflow-ruddy.vercel.app/admin) · [CI results](https://github.com/ayush-barot/domainflow/actions) · [Technical guide](docs/TECHNICAL_GUIDE.md)

> **Brand note:** Nexora is a working development name; commercial clearance is pending. Existing live links still refer to DomainFlow until the upgrade is verified.

> **Project status:** Hosted development preview. Internal reservations and DNS configuration management are available. Public subdomain issuance and payments are not enabled.

[Previous DomainFlow landing screenshot](docs/screenshots/landing.png) — pre-redesign reference.

## Key features

- **Domain registry:** Availability checks, unique name reservations and ownership controls, with up to five reservations per account.
- **DNS management:** Preview, save, edit and request deletion of A, AAAA, CNAME and TXT records.
- **Account security:** Argon2 password hashing, 30-minute JWT sessions, password changes and invalidation of previous tokens.
- **Admin console:** Search users and domains, view owner emails and reservation dates, export complete user and domain registries as CSV, and review abuse reports.
- **Developer tools:** Six-style rule-based name generator, internal availability checks, stored DNS health diagnostics and manual hosting guides for Vercel, Netlify, GitHub Pages and Render.
- **Workspace analytics:** Current owned reservations, DNS record distribution, pending changes and quota alerts.
- **Commercial preview:** Proposed Free, Pro and Business pricing; no checkout, subscription activation or payment collection. Existing five-name quota remains unchanged.
- **Abuse prevention:** Duplicate report checks, per-account quotas and moderation audit logs.
- **Deployment:** Hosted on Vercel and Neon, with Docker Compose support for independent hosting.

## Architecture

```mermaid
flowchart LR
    U[Browser] --> F[React / TypeScript]
    F --> A[FastAPI]
    A --> DB[(Neon PostgreSQL)]
    A -. Operator reconciliation .-> P[PowerDNS]
    P -. Pending delegation .-> Z[Parent DNS zone]
```

The frontend communicates with authenticated REST APIs. PostgreSQL stores users, reservations, DNS configurations, abuse reports and audit events. PowerDNS publication is disabled until a delegated parent zone is configured.

## Domain and DNS workflow

```mermaid
flowchart LR
    A[Check availability] --> B[Reserve name]
    B --> C[Configure DNS]
    C --> D[(Save pending record)]
    D -. Future publication .-> E[Authoritative DNS]
```

Reservations are internal, not purchased or publicly registered domains. DNS changes are ownership-checked and stored for operator reconciliation. CNAME conflict checks and TTL validation prevent invalid configurations.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite, CSS |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy |
| Database | PostgreSQL, Neon |
| Security | JWT, Argon2, role-based access |
| DNS adapter | PowerDNS |
| Testing | Pytest, Playwright |
| Infrastructure | Vercel, Docker Compose, Nginx, GitHub Actions |

## Screenshots

<!-- screenshot-gallery-start -->

| User workspace | DNS manager |
| --- | --- |
| ![User workspace](docs/screenshots/workspace.png) | ![DNS manager](docs/screenshots/dns-manager.png) |
| **Admin console** | **Mobile layout** |
| ![Admin console](docs/screenshots/admin.png) | [View mobile screenshot](docs/screenshots/mobile.png) |

<!-- screenshot-gallery-end -->

Screenshots are from an earlier successful browser test using synthetic accounts; the dedicated admin page and subsequent changes may differ.

## Getting started

For local development, use Python 3.11+, Node.js 22 and PostgreSQL. Configure `DATABASE_URL` and `JWT_SECRET` using the environment example. Never commit real credentials.

From the backend directory:

```bash
python -m pip install -r requirements.txt
python migrate.py
uvicorn main:app --host 127.0.0.1 --port 8000
```

From the frontend directory:

```bash
npm install
npm run dev
```

Alternatively, configure the environment and run `docker compose up --build`. See the [deployment guide](deploy/DEPLOYMENT.md) for complete setup instructions.

## Testing

| Verified check | Result |
| --- | --- |
| Backend Pytest (CI #41) | 32 passed, 1 warning |
| Frontend build and Docker/PostgreSQL smoke tests | Passed |
| Consolidated CI #46 | Passed |
| Browser end-to-end run #42 | Passed |
| Hosted health and availability endpoints | HTTP 200 |
| Unauthenticated account access | HTTP 401 |

[CI #41](https://github.com/ayush-barot/domainflow/actions/runs/48332354481) · [CI #46](https://github.com/ayush-barot/domainflow/actions/runs/48332883125) · [Browser #42](https://github.com/ayush-barot/domainflow/actions/runs/48332883076). These are verified historical runs, not a claim that every subsequent commit passed.

## Release status

The upgrade is being developed on `nexora-upgrade` (tracked in [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md)). Historical baseline runs for `389f732` showed `DomainFlow CI` #105 passing while `DomainFlow Browser` #101 failed after the administrator console moved to `/admin`. Do not treat this branch as production-ready.

- Complete remaining authentication, DNS editor and administrator controls.
- Isolate preview data and verify backup restoration, security headers and distributed rate limiting.
- Finish persistent notifications, activity history, developer API access and CLI (Phase 8 deferred).
- Finish subscription and billing foundations; real payment processing is deferred until launch.
- Run current regression tests and regenerate screenshots before release.
- Public DNS and TLS verification require a real delegated parent zone and authoritative DNS infrastructure.

See [release acceptance checklist](deploy/RELEASE_ACCEPTANCE.md), [current API reference](docs/NEXORA_API.md) and [development progress](DEVELOPMENT_PROGRESS.md).

## Documentation

[Technical reference and API overview](docs/TECHNICAL_GUIDE.md) · [Deployment](deploy/DEPLOYMENT.md) · [PowerDNS setup](deploy/POWERDNS.md) · [Production checklist](deploy/PRODUCTION_CHECKLIST.md) · [Infrastructure options](deploy/FREE_INFRASTRUCTURE.md)

Public DNS, payment processing and production security review remain pending. Preview and production currently share a database.
