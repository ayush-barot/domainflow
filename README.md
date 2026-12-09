# DomainFlow

Self-hosted subdomain provisioning and DNS management platform.

## Status
Early development. No public DNS provisioning is active yet.

## Architecture
React + TypeScript frontend, FastAPI backend, PostgreSQL, PowerDNS, Nginx and Docker. No Vercel dependency. Public operation requires a delegated parent domain, reachable infrastructure and TLS.

## Roadmap
- Local development and automated tests
- Authentication and ownership-aware subdomain reservations
- DNS provisioning with restricted credentials and reconciliation
- Abuse reporting, rate limits and administration
- Self-hosted deployment and TLS

Never commit secrets or production credentials.
