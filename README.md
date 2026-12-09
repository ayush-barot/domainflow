# DomainFlow

**Your name. Your space online.**

Self-hosted subdomain provisioning and DNS management platform, built with React, TypeScript, FastAPI and PostgreSQL.

> Development preview: database reservations are implemented in source code. Public DNS, HTTPS and production deployment are not active. Builds and tests have not yet been verified.

## System architecture

```mermaid
flowchart TD
    U[Browser] --> F[React and TypeScript]
    F --> A[FastAPI REST API]
    A --> DB[(PostgreSQL)]
    A -. Planned .-> D[PowerDNS]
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

## Database relationships

```mermaid
erDiagram
    USERS ||--o{ DOMAINS : owns
    USERS {
        int id PK
        string email UK
        string password_hash
    }
    DOMAINS {
        int id PK
        string name UK
        int owner_id FK
        datetime created_at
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

Availability refers only to the local registry, not external DNS. The landing page currently connects to name validation only.

## Local development

Requires Python 3.11+, Node.js 22 and a PostgreSQL instance. Set DATABASE_URL and JWT_SECRET in your environment using .env.example as a reference. Never commit real secrets.

Backend, from the backend directory:

```bash
python -m pip install -r requirements.txt
python db.py
uvicorn main:app --host 127.0.0.1 --port 8000
```

Frontend, from the frontend directory:

```bash
npm install
npm run dev
```

Tests, from backend: `pytest`. Frontend build, from frontend: `npm run build`. These commands are documented but not yet verified. See [authentication setup](backend/AUTH.md).

## Screenshots

Actual screenshots will be added after the application is built and rendered. No fabricated live screenshots.

## Roadmap

- [x] Project foundation and landing page source
- [x] Authentication and database model source
- [x] Ownership-aware domain reservation API source
- [ ] Frontend registration and account dashboard
- [ ] PowerDNS provisioning and reconciliation
- [ ] Migrations, abuse controls, rate limits and email verification
- [ ] CI and verified integration tests
- [ ] Self-hosted deployment, parent domain and TLS

No Vercel dependency. Public operation requires reachable infrastructure and a delegated parent domain.
