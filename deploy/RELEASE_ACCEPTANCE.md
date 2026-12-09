# Nexora release acceptance

Do not merge `nexora-upgrade` into `main` or promote a production deployment until every applicable gate passes and the owner approves promotion.

| Gate | Required evidence | Current status |
| --- | --- | --- |
| Source | Reviewed branch diff, no credentials or private data in tracked files | Verified locally on `nexora-upgrade` |
| Build | TypeScript and Vite production build, backend Pytest, Docker smoke checks | Local build & Pytest verified; Docker Compose CI pending push |
| Browser | Registration, login, session reload, quota, reservation, DNS preview/save/edit/delete, health check, notifications, billing, API keys, admin sign-in, moderation, responsive navigation | Locally verified via `tests/browser/test_ui.py`; remote CI pending push |
| Developer utilities | Name generator, registry availability, owned DNS diagnostics, SSRF guardrails, provider templates | Verified in `backend/test_developer_tools.py` |
| Analytics & Phase 8 | Owner-scoped analytics, persistent notifications, activity history, scoped API keys, genuine CLI | Verified in `backend/test_phase8.py` |
| Security | Auth expiry/rotation, role and ownership denial, trusted proxies, distributed rate limiting, security headers | Verified in `backend/test_auth.py`, `test_admin.py`, `test_security.py` |
| Billing | Disabled payment provider, preserved 5-domain preview quota, idempotent webhook lifecycle | Verified in `backend/test_billing.py`; live Stripe intentionally disabled |
| Data | Separate staging database, PostgreSQL migration `001`–`008` run, backup and restore drill | Migration scripts prepared; separate staging Neon branch & restore drill pending operator |
| Public DNS | Delegated operator-controlled zone, authoritative PowerDNS, reconciliation retry and drift tests | Reconciliation & drift logic tested locally; real parent zone & PowerDNS externally blocked |
| Documentation | Current screenshots, `docs/NEXORA_API.md`, `docs/CLI.md`, setup, security & rollback docs | Complete on `nexora-upgrade` |

## Verification & Rollback Procedure

1. Push verified `nexora-upgrade` commits to `origin` after GitHub authentication and confirm both `DomainFlow CI` and `DomainFlow Browser` pass on the exact candidate SHA.
2. Provision an isolated Neon staging branch before running any mutation smoke tests against a hosted preview.
3. Back up production PostgreSQL (`sh deploy/backup.sh ./backups`) and verify restoration on a disposable database before running `python backend/migrate.py` (`001`–`008`).
4. Preserve the current production Vercel deployment ID / `main` commit SHA (`7db1b9c`) before promoting. To roll back:
   - Revert Vercel production deployment to the prior verified production deployment in the Vercel dashboard (or `vercel rollback`), and
   - Keep database schema changes additive (all migrations `001`–`008` are additive/non-destructive to existing user/domain rows, except `005` dropping the single-record-per-type unique constraint in favor of `(domain_id, kind, value)`).
5. Smoke-test `/health` and `/api/v1/domains/availability` read-only after promotion.
