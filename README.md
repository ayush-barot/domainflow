# DomainFlow

**Your name. Your space online.**

Full-stack domain reservation and DNS management platform, built with React, TypeScript, FastAPI and PostgreSQL, with an optional self-hosted architecture.

> **Live application:** [domainflow-ruddy.vercel.app](https://domainflow-ruddy.vercel.app) — hosted on Vercel and Neon PostgreSQL. Internal reservations and DNS desired-state management work; public subdomain issuance is not enabled. This is a portfolio-ready development preview, not a production DNS registrar.

[![CI](https://github.com/ayush-barot/domainflow/actions/workflows/ci.yml/badge.svg)](https://github.com/ayush-barot/domainflow/actions/workflows/ci.yml)

## Hosted architecture

```mermaid
flowchart LR
    U[Browser over HTTPS] --> V[Vercel React and TypeScript]
    V --> A[FastAPI Python function]
    A --> N[(Neon PostgreSQL)]
    A -. Future operator-controlled publication .-> P[PowerDNS]
    P -. Delegation pending .-> Z[Parent DNS zone]
```

Verified production deployment at `3734ff9`: live health and availability returned HTTP 200; unauthenticated account access returned 401. [CI run 41](https://github.com/ayush-barot/domainflow/actions/runs/48332354481) at earlier commit `e4cd852` passed 32 backend tests (one warning), frontend build and Docker/PostgreSQL smoke checks. Latest commit CI and browser checks must be verified separately.

## System architecture

```mermaid
flowchart TD
    U[Browser] --> F[React and TypeScript]
    F --> A[FastAPI REST API]
    A --> DB[(PostgreSQL)]
    A -. Adapter source, live writes disabled .-> D[PowerDNS]
    D -. Planned .-> P[Delegated parent domain]
    N[Nginx and TLS - planned] -.-> F
```

## Authentication workflow

```mermaid
flowchart TD
    A[Email and password] --> B[Validate request]
    B --> C[Argon2 password hashing or verification]
    C --> D[(Users table)]
    D --> E[Issue JWT - 30 minute expiry]
    E --> F[Protected API]
```

## Domain registration workflow

```mermaid
flowchart TD
    A[Search name] --> B[Normalize and validate DNS label]
    B --> C{Reserved or taken?}
    C -->|Yes| D[Reject name]
    C -->|No| E[Authenticate user]
    E --> F[Insert unique reservation]
    F --> G{Database conflict?}
    G -->|Yes| D
    G -->|No| H[Associate name with owner]
    H -. Future phase .-> I[Provision real DNS record]
```

## DNS engine architecture

```mermaid
flowchart TD
    U[Authenticated domain owner] --> A[FastAPI DNS preview endpoint]
    A --> B{Ownership verified?}
    B -->|No| X[Reject request]
    B -->|Yes| C[Validate record type, value and TTL]
    C --> D[Build scoped RRset]
    D --> E[Return preview - applied false]
    D -. Internal adapter, not exposed for live writes .-> F[PowerDNS API]
    F -. Deployment pending .-> G[Authoritative DNS server]
```

Supported record types: A, AAAA, CNAME and TXT. TTL range: 60–86400 seconds. The preview restricts changes to the exact owned subdomain. The internal adapter uses PowerDNS RRset replacement; it is not wired to live user writes. No records are persisted or published by the preview endpoint.

Before enabling live publication, provision a dedicated delegated zone and private API access, verify reconciliation and deletion cleanup, complete production abuse response and concurrency testing, and verify live behavior in an isolated test zone first. Desired-state storage, conflict checks and basic quotas already exist.

Reference: [PowerDNS zone API](https://docs.powerdns.com/authoritative/http-api/zone.html).

## DNS persistence and reconciliation

```mermaid
flowchart TD
    A[Owner submits DNS record] --> B[Validate ownership and conflicts]
    B --> C[(Save desired record as pending)]
    C --> D[Operator runs reconciliation]
    D --> E{Publishing enabled?}
    E -->|No| F[Leave records pending]
    E -->|Yes| G[Send scoped RRset changes to PowerDNS]
    G --> H{Server accepted?}
    H -->|No| I[Rollback and retain pending state]
    H -->|Yes| J[Mark applied or remove deletion tombstones]
    I --> D
```

The registry supports one value per record type per owned subdomain. The preview endpoint remains non-mutating. Record storage endpoints persist desired state without publishing. CNAME cannot coexist with A, AAAA or TXT in desired state. Domain release is blocked until all stored records and deletion tombstones are removed through reconciliation.

Publishing is disabled by default. An operator must configure a dedicated delegated zone, private PowerDNS API URL and secret, and explicitly set DNS_PUBLISH_ENABLED=true before running `python reconcile_dns.py` from backend. Use an isolated zone for verification first. Never expose the DNS API publicly. The operator script processes pending changes, not arbitrary drift; continuous scheduling, zone binding, full drift detection and public resolution verification remain pending. Do not change the configured parent zone after publishing records without a controlled migration. Applied status means the server accepted the request, not that public resolution or HTTPS works.

The dashboard supports listing, saving, replacing and requesting deletion of desired DNS records, in addition to preview. Status is pending, deletion pending or accepted by the DNS server; none establishes public resolution.

## Database relationships

```mermaid
erDiagram
    USERS ||--o{ DOMAINS : owns
    DOMAINS ||--o{ DNS_RECORDS : configures
    USERS {
        int id PK
        string email UK
        string password_hash
        boolean is_admin
    }
    DOMAINS {
        int id PK
        string name UK
        int owner_id FK
        datetime created_at
    }
    DNS_RECORDS {
        int id PK
        int domain_id FK
        string kind
        string value
        int ttl
        boolean dirty
        boolean deleted
    }
```

## API overview

| Method | Endpoint | Access |
| --- | --- | --- |
| GET | /health | Public |
| POST | /api/v1/auth/register | Public |
| POST | /api/v1/auth/login | Public |
| GET | /api/v1/auth/me | Authenticated |
| POST | /api/v1/domains/validate | Public |
| GET | /api/v1/domains/availability | Public |
| POST | /api/v1/domains | Authenticated |
| GET | /api/v1/domains | Authenticated |
| DELETE | /api/v1/domains/{domain_id} | Owner only |
| POST | /api/v1/domains/{domain_id}/dns/preview | Owner only |
| GET | /api/v1/domains/{domain_id}/dns/records | Owner only |
| PUT | /api/v1/domains/{domain_id}/dns/records | Owner only |
| DELETE | /api/v1/domains/{domain_id}/dns/records/{kind} | Owner only |
| GET | /api/v1/admin/stats | Admin only |
| GET | /api/v1/admin/users | Admin only |
| GET | /api/v1/admin/domains | Admin only |

Availability refers only to the local registry, not external DNS. The landing page checks local registry availability and links to the account workspace.

## User workspace

```mermaid
flowchart TD
    A[Landing page] --> B[Check registry availability]
    A --> C[Sign in or create account]
    C --> D[Account workspace]
    D --> E[Reserve or release domain]
    D --> F[Select owned domain]
    F --> G[Enter DNS record and TTL]
    G --> H[Validate and preview RRset]
    H --> I[Not published]
```

The responsive workspace uses an in-memory access token, shows account details and reservations, and offers DNS previews. Refreshing the page signs the user out. Public DNS publishing is not available. Browser and integration tests remain pending.

## Administration

```mermaid
flowchart TD
    A[Authenticated account] --> B{Database admin role?}
    B -->|No| C[403 Forbidden]
    B -->|Yes| D[Admin console]
    D --> E[User and domain statistics]
    D --> F[Paginated user registry]
    D --> G[Paginated domain registry]
```

The registry overview is read-only; the moderation console supports review and dismissal of abuse reports. Public registration cannot grant administrator access. A trusted operator can promote an existing account from the backend directory using `python promote_admin.py user@example.com`, or revoke the role using `python promote_admin.py user@example.com --revoke`. Never expose this command publicly.

For a fresh database, `python db.py` creates the current schema. Existing PostgreSQL development databases require a schema update before using this version: `ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE;`. Back up first. Formal migrations are pending.

## Security and abuse reporting

```mermaid
flowchart TD
    A[Incoming API request] --> B{IP request limit}
    B -->|Exceeded| C[429 Too Many Requests]
    B -->|Allowed| D[Authentication and authorization]
    D --> E[Domain quota and ownership checks]
    D --> F[Submit abuse report]
    F --> G[Administrator review]
    G --> H[Reviewed or dismissed]
    H --> I[(Moderation audit event)]
```

Initial limits: five reservations per account, ten authentication requests per minute per IP and 120 other API requests per minute per IP. The bounded in-memory limiter is per process, not distributed; deployment needs trusted proxy configuration and shared rate limits. Reports require an authenticated account. Admin reviews are recorded in an audit table; reviewing a report does not suspend a domain or change DNS. Moderation UI and audit viewing are implemented in source; full security audit logging is pending. Email verification, recovery, distributed throttling and production security testing are still required.

| Method | Endpoint | Access |
| --- | --- | --- |
| POST | /api/v1/abuse/reports | Authenticated |
| GET | /api/v1/admin/reports | Admin |
| PATCH | /api/v1/admin/reports/{report_id} | Admin |
| GET | /api/v1/admin/audit | Admin |

For a fresh or known legacy PostgreSQL development database, back up first and run `python migrate.py` from backend. This adds the known missing administrator column and creates missing tables, under a transaction and advisory lock. This is not a general versioned migration framework.

## Self-hosted infrastructure

```mermaid
flowchart TD
    B[Browser] -. Future public HTTPS .-> H[Host Nginx and TLS]
    H -.-> W[Container Nginx - loopback port 8080]
    L[Local browser] --> W
    W --> F[React static frontend]
    W --> A[FastAPI private network]
    A --> P[(PostgreSQL persistent volume)]
    O[Trusted operator] -. Separate management network .-> D[PowerDNS authoritative server]
```

Docker Compose builds the frontend and backend, initializes the development schema, and runs PostgreSQL with a persistent volume. The web port is bound to loopback; database and API ports are private. DNS publishing remains disabled. See [deployment instructions](deploy/DEPLOYMENT.md), [Nginx TLS template](deploy/nginx/domainflow.conf.example) and [PowerDNS infrastructure guide](deploy/POWERDNS.md). PowerDNS installation, certificate issuance and public deployment are not part of the default stack. Container builds passed in CI run #2.

## Local development

Requires Python 3.11+, Node.js 22 and a PostgreSQL instance. Set DATABASE_URL and JWT_SECRET in your environment using .env.example as a reference. Never commit real secrets.

Backend, from the backend directory:

```bash
python -m pip install -r requirements.txt
python migrate.py
uvicorn main:app --host 127.0.0.1 --port 8000
```

Frontend, from the frontend directory:

```bash
npm install
npm run dev
```

Tests, from backend: `pytest`. Frontend build, from frontend: `npm run build`. Backend tests and the frontend build passed in CI run #2. See [authentication setup](backend/AUTH.md).

## DNS management and moderation interfaces

```mermaid
flowchart TD
    A[Signed-in user] --> B[Select owned reservation]
    B --> C[List desired DNS records]
    C --> D[Add, edit or request deletion]
    D --> E[Pending synchronization]
    A --> F[Submit abuse report]
    F --> G[Administrator review]
    G --> H[Review or dismiss with note]
    H --> I[Moderation audit log]
```

Both interfaces use authenticated backend APIs. DNS publishing and domain suspension are not activated by these controls. The main browser workflow passed in run #3.

## Continuous integration

```mermaid
flowchart TD
    A[GitHub push or pull request] --> B[Backend pytest]
    A --> C[TypeScript and frontend build]
    A --> D[Docker Compose and PostgreSQL smoke test]
    B --> E[CI results]
    C --> E
    D --> E
```

[GitHub Actions runs](https://github.com/ayush-barot/domainflow/actions). CI uses disposable test credentials and a local database. DNS publication remains disabled. Test source and workflow configuration are not proof of a passing run; consult the actual run results.

## Verified test results

[CI run #2](https://github.com/ayush-barot/domainflow/actions/runs/48319402070), December 9, 2026, verified at commit `adf8d1f`.

| Check | Result |
| --- | --- |
| Backend pytest | 21 passed, 1 warning (2.24 seconds) |
| TypeScript and production frontend build | Passed |
| Docker Compose configuration and container build | Passed |
| HTTP health and landing page smoke checks | Passed |
| PostgreSQL registration and domain reservation smoke test | Passed |

The backend log reports a Starlette TestClient deprecation warning; the runner also reports older action runtime deprecations. These did not fail the checks. Real PowerDNS integration, production security and public deployment remain unverified.

Latest [CI run #9](https://github.com/ayush-barot/domainflow/actions/runs/48321355287): **23 backend tests passed**, one warning, in 1.77 seconds; frontend and Compose jobs passed. [Browser run #3](https://github.com/ayush-barot/domainflow/actions/runs/48321129800) passed on the earlier logout-fix commit. The screenshot artifact is available from that run.

## Screenshots

<!-- screenshot-gallery-start -->

### Landing page

![Landing page](docs/screenshots/landing.png)

### User workspace

![User workspace](docs/screenshots/workspace.png)

### DNS manager

![DNS manager](docs/screenshots/dns-manager.png)

### Admin console

![Admin console](docs/screenshots/admin.png)

### Mobile layout

![Mobile layout](docs/screenshots/mobile.png)

<!-- screenshot-gallery-end -->

The [browser workflow](https://github.com/ayush-barot/domainflow/actions/workflows/browser.yml) captures actual Chromium screenshots from the Docker-hosted application using synthetic test accounts. Open a successful run and download its `website-screenshots` artifact to view the landing page, user workspace, DNS manager, admin console and mobile layout. Images above were captured in the successful browser run #3 using synthetic accounts.

```mermaid
flowchart TD
    A[Start isolated Docker stack] --> B[Chromium desktop workflow]
    B --> C[Registration and domain reservation]
    C --> D[DNS preview, save, edit and deletion]
    D --> E[Abuse report and admin review]
    E --> F[Mobile layout check]
    F --> G[Upload screenshot artifact]
```

Browser run #3 passed; the screenshot artifact is available. DNS publication remains disabled.

## Free infrastructure candidates

See [free infrastructure and operator handoff](deploy/FREE_INFRASTRUCTURE.md) for evaluated server and parent-zone options. Zero-cost operation is a goal, not a guarantee. No external infrastructure has been provisioned.

## Hosted application

[Open DomainFlow](https://domainflow-ruddy.vercel.app). The Vercel production deployment at commit `3f67dee` was verified via live health and availability endpoints; the existing `aayush` reservation was returned as unavailable. Registration, reservation, DNS creation, replacement and deletion requests were manually exercised in the hosted preview and verified in Neon PostgreSQL. Public DNS remains disabled; the portal is not a live free domain registrar. Self-hosted Docker remains supported. The hosted preview and production currently share the DomainFlow database.

## Account security

Authenticated users can change their password by supplying their current password. New access tokens contain a keyed password-hash stamp, so password changes invalidate older tokens without a schema migration. Deploying this change also invalidates legacy tokens; sign in again. Password change attempts share the authentication rate limit, which is per process and not a distributed production control. Email verification and forgot-password delivery require a configured mail provider and remain pending. Regression test added; consult CI for verified results.

## Abuse prevention

Report submission validates trimmed reasons, rejects duplicate open reports from the same account for the same name, and limits each account to ten open reports. PostgreSQL user-row locking serializes submissions by reporter. Moderation remains admin-only with audit events. These controls do not suspend domains or publish DNS. Added regression tests; CI verification pending.

```mermaid
flowchart TD
    A[Authenticated report] --> B[Validate name and reason]
    B --> C[Check duplicate and account quota]
    C --> D[Open report]
    D --> E[Admin review]
    E --> F[Audit event]
```

## Database optimization

PostgreSQL primary keys, unique email and name constraints, ownership and DNS indexes were inspected on the hosted database. The compound index `ix_abuse_reports_reporter_status_name` was applied to Neon and added to model metadata and idempotent migration `002_abuse_lookup_index.sql`. It supports duplicate and quota lookups; no measured performance improvement is claimed. The existing database rows were not changed.

## Dedicated administration console

Open `/admin` and sign in with an administrator account. The console supports email/domain search, paginated owner email and reservation timestamps, and CSV export of the current domain page. The existing workspace admin panel remains available. Backend administrator checks protect every registry query. Sessions remain in memory and expire. Historical user signup timestamps and registration trend analytics are not implemented; no sales data is collected. Deployment and new regression tests require verification.

## Production readiness

See the [production release gates](deploy/PRODUCTION_CHECKLIST.md). Public mode is a closed-registration staging mode with basic fail-closed configuration validation, not launch approval. The [database backup script](deploy/backup.sh) exports a private PostgreSQL archive; restore verification and off-site encryption remain operator tasks.

```mermaid
flowchart TD
    A[Verified application build] --> B[Configuration preflight]
    B --> C[Private staging]
    C --> D[Security review and restore drill]
    D --> E[Delegated DNS and TLS verification]
    E --> F[Operator launch approval]
```

## Roadmap

- [x] Project foundation and landing page source
- [x] Authentication and database model source
- [x] Ownership-aware domain reservation API source
- [x] Frontend registration and account dashboard source
- [x] PowerDNS adapter and DNS preview source
- [x] Read-only admin dashboard and role checks source
- [x] Abuse reporting, moderation review and audit API source
- [x] Abuse submission, moderation and audit UI source
- [ ] DNS suspension workflow
- [x] DNS desired-state storage and opt-in reconciliation script source
- [x] Persistent DNS record management UI source
- [ ] Live DNS verification and scheduled reconciliation
- [x] Initial rate limits, domain quota and development schema upgrade source
- [ ] Versioned migrations, distributed limits and email verification
- [x] CI workflow and additional regression test source
- [x] Verify initial CI results (21 backend tests and build/smoke checks passed)
- [x] Browser end-to-end workflow verified (run #3)
- [ ] Dependency warning review
- [x] Docker Compose, Nginx and TLS configuration templates
- [x] Container builds verified in CI
- [x] Actual browser screenshots embedded
- [x] Initial staging preflight and backup script source
- [ ] Production security review, PowerDNS server, parent domain and public TLS deployment

No Vercel dependency. Public operation requires reachable infrastructure and a delegated parent domain.
