# Security, Database Isolation, Backup Restoration & Future DNS Activation

## 1. Database Isolation (Preview vs. Production)
Existing preview and production deployments must not share the same database before running destructive or mutation tests.
1. Create a separate Neon branch (or separate PostgreSQL database) for staging/preview.
2. Assign the staging branch `DATABASE_URL` and a distinct `JWT_SECRET` exclusively to the Vercel Preview environment.
3. Keep the Production Neon `DATABASE_URL` isolated to the Production environment only.

## 2. Backup & Restoration Drill Procedure
1. Create a PostgreSQL custom-format backup from the repository root:
   ```bash
   sh deploy/backup.sh ./backups
   ```
2. Verify restoration into a **separate disposable database** (never overwrite production directly):
   ```bash
   createdb -h localhost -U domainflow domainflow_restore_test
   pg_restore -h localhost -U domainflow -d domainflow_restore_test --clean --if-exists ./backups/domainflow-<timestamp>.dump
   ```
3. Confirm row counts across `users`, `domains`, `dns_records`, `abuse_reports`, `audit_events`, and `plans` before relying on any backup.

## 3. Trusted Proxies & Distributed Rate Limiting
- Set `TRUSTED_PROXY_IPS` to the exact reverse-proxy IPs/CIDRs (e.g. `172.30.90.10/32` for Docker Nginx). Untrusted `X-Forwarded-For` headers are ignored so clients cannot spoof rate-limit keys.
- Set `RATE_LIMIT_BACKEND=database` for multi-worker Uvicorn or Vercel serverless deployments so `rate_limit_buckets` enforces shared throttling across instances.

## 4. Future Public DNS Activation Steps (Operator Only)
Public DNS publishing remains **disabled** (`DNS_PUBLISH_ENABLED=false`) until an operator provisions infrastructure:
1. Acquire/delegate a real operator-controlled parent domain and redundant authoritative PowerDNS servers (UDP/TCP 53 public, HTTP API 8081 restricted to private/loopback operator access only).
2. Configure `DNS_PARENT_ZONE`, `PDNS_API_URL`, and `PDNS_API_KEY` in the operator environment (never expose `PDNS_API_KEY` to Vercel/public APIs).
3. Test `python backend/reconcile_dns.py` against an isolated staging zone first (`DNS_PUBLISH_ENABLED=true`).
4. Run `detect_drift()` verification and monitor `sync_error` / `dns_record_history` in `/admin` before enabling scheduled reconciliation.
