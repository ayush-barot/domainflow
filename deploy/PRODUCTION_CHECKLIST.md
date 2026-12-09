# Production release gates

DomainFlow is a tested development preview, not an approved public domain registry.

## Before exposing the portal
- Obtain a hostname and delegated parent zone that the operator controls; confirm provider terms permit public subdomain delegation.
- Obtain an always-on reachable server, configure firewall, OS updates, SSH keys, TLS and renewal.
- Use separately generated secrets, PostgreSQL backups with off-site encryption, and restore drills in an isolated database.
- Run current CI and browser checks, dependency scans, and an independent security review.
- Configure trusted proxy addresses and shared rate limiting before multi-worker deployment.
- Run the public configuration preflight. Keep registration and DNS publishing disabled during private staging.

## Before opening registration or DNS
- Implement email verification and account recovery, abuse handling and DNS suspension, durable audit logs, quotas and monitoring.
- Deploy redundant authoritative DNS, confirm delegation, restrict the management API, validate a dedicated test zone with actual DNS queries.
- Bind desired state to the intended zone, test retries and cleanup against PowerDNS, implement scheduled reconciliation and drift detection.
- Publish acceptable-use and privacy policies, abuse contact and takedown procedures.
- Verify rollback and emergency suspension procedures.

## Backups
From the repository root run `sh deploy/backup.sh /path/to/private/backups`. The script exports a custom-format PostgreSQL dump, checks its archive listing and restricts permissions. It does not encrypt or transfer backups. Verify restoration into a separate disposable database before relying on any backup. Never commit dumps or production secrets.

Public mode is intentionally a closed-registration staging mode, not a production-ready claim. The preflight checks basic settings only and cannot verify DNS ownership, certificate validity, actual secret randomness or network exposure.
