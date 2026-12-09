# Nexora release acceptance

Do not merge the upgrade into main or promote a production deployment until the applicable gates pass. A green build alone is insufficient.

| Gate | Required evidence |
| --- | --- |
| Source | Reviewed branch diff, no credentials or private data in tracked files |
| Build | TypeScript and Vite production build, backend Pytest, Docker smoke checks |
| Browser | Registration, login, quota, reservation, DNS preview/save/edit/delete, admin sign-in, report moderation, responsive navigation |
| Developer utilities | Name suggestions, registry availability, owned DNS diagnostics, provider guides |
| Analytics | Actual owner-scoped counts and admin access checks; CSV formula safety |
| Data | Separate staging database, backup and successful restore drill |
| Security | Auth expiry, role and ownership denial tests, trusted proxies, distributed rate limiting, security header checks |
| Billing | No actual checkout until approved; preserve existing quota and never simulate paid activation |
| Public DNS | Delegated operator-controlled zone, real DNS resolution, reconciler retry and drift tests |
| Documentation | Current screenshots, API reference, reproducible setup and limitations |

## Verification procedure

1. Review GitHub Actions results for the exact candidate commit. Resolve failures without disabling tests.
2. Use a disposable local Docker database for integration tests; never use production data or credentials.
3. Run the frontend build with `npm --prefix frontend run build`.
4. Run the existing Pytest and Playwright workflows as configured by the repository.
5. Verify isolated preview deployment, including browser security headers and no unexpected external requests.
6. Capture new screenshots using synthetic accounts only.
7. Review changes and migration compatibility before production promotion. Preserve the previous verified deployment for rollback.
8. Smoke-test production read-only health and availability endpoints after promotion.

## Deferred work

Phase 8 persistent activity, notifications, API keys and CLI remain incomplete. Payment processing is intentionally disabled. Subscription backend is not yet implemented. The existing admin browser regression must be resolved before release. No real delegated DNS zone is configured.

Do not publish private credentials, admin data or backup files. See PRODUCTION_CHECKLIST.md for infrastructure and operational gates.
