# Nexora REST API Reference

Base URL: `/api/v1` (plus `/health` at root).

> **Important scope notes:**
> - Internal domain reservations and DNS desired-state records do not register public domains or publish live DNS records while `DNS_PUBLISH_ENABLED` is disabled.
> - Developer tools (`POST /api/v1/tools/names`, `GET /api/v1/tools/dns-health/{domain_id}`, `GET /api/v1/tools/workspace-summary`) operate strictly against the local database and rule-based logic; no external network probes or paid AI APIs are used.

## System & Health

### `GET /health`
- **Access:** Public
- **Response (`200 OK`):**
  ```json
  {
    "status": "ok",
    "dns_provisioning": false
  }
  ```

## Authentication (`/api/v1/auth`)

Access tokens are HS256 JWTs expiring in 30 minutes (`iss: "domainflow"`, `aud: "domainflow-api"`). Sessions also issue an `HttpOnly`, `SameSite=Lax` refresh cookie (`nexora_refresh`, path `/api/v1/auth`) backed by `auth_sessions` so page refreshes restore sessions securely without `localStorage`, and `logout` / `logout-all` / password changes / password resets immediately revoke prior tokens.

### `POST /api/v1/auth/register`
- **Access:** Public (disabled with `403` when `DOMAINFLOW_PUBLIC_MODE=true`)
- **Rate limit:** 10 requests / 60s per client IP (shared with auth endpoints)
- **Request body:**
  ```json
  {
    "email": "user@example.com",
    "password": "at-least-12-characters"
  }
  ```
- **Responses:**
  - `201 Created`: `{"access_token": "<jwt>", "token_type": "bearer", "session_id": "..."}` (sets `nexora_refresh` cookie)
  - `403 Forbidden`: Registration closed during private staging
  - `409 Conflict`: Account could not be registered (duplicate email)
  - `422 Unprocessable Entity`: Invalid email or password length outside `12..128`

### `POST /api/v1/auth/login`
- **Access:** Public
- **Rate limit:** 10 requests / 60s per client IP
- **Request body:** `{"email": "user@example.com", "password": "..."}`
- **Responses:**
  - `200 OK`: `{"access_token": "<jwt>", "token_type": "bearer", "session_id": "..."}` (sets `nexora_refresh` cookie)
  - `401 Unauthorized`: Invalid credentials
  - `403 Forbidden`: Account is suspended

### `POST /api/v1/auth/refresh`
- **Access:** Valid `nexora_refresh` HttpOnly cookie
- **Response (`200 OK`):** Rotates the refresh cookie atomically and returns a new `access_token` (`401` if expired, revoked, or replayed).

### `POST /api/v1/auth/logout` & `POST /api/v1/auth/logout-all`
- **Access:** `logout` revokes the current session and clears the refresh cookie; `logout-all` requires Bearer JWT, increments `session_version`, and revokes all active sessions for the user.

### `GET /api/v1/auth/sessions` & `DELETE /api/v1/auth/sessions/{session_id}`
- **Access:** Bearer JWT required
- Lists active sessions (`session_id`, `user_agent`, `created_at`, `last_seen_at`, `expires_at`, `current`) or revokes a specific owned session (`204 No Content`).

### `GET /api/v1/auth/me` & `PATCH /api/v1/auth/profile`
- **Access:** Bearer JWT required
- `GET /me` returns `id`, `email`, `is_admin`, `display_name`, `email_verified`, `is_active`, and `created_at` (null for legacy accounts without recorded signup timestamps).
- `PATCH /profile` updates `display_name`.

### `POST /api/v1/auth/verify-email/request` & `POST /api/v1/auth/verify-email/confirm`
- Generates/consumes single-use 24-hour SHA-256 hashed verification tokens. Outbound email delivery uses a disabled preview adapter unless configured; accounts are never marked verified without token confirmation.

### `POST /api/v1/auth/forgot-password` & `POST /api/v1/auth/reset-password`
- `forgot-password` returns a generic `200` message regardless of account existence (anti-enumeration) and prepares a 30-minute single-use token.
- `reset-password` validates the token, updates the Argon2 password hash, increments `session_version`, and revokes all active sessions.

### `POST /api/v1/auth/change-password`
- **Access:** Bearer JWT required
- **Rate limit:** 10 requests / 60s per client IP
- **Request body:**
  ```json
  {
    "current_password": "...",
    "new_password": "..."
  }
  ```
- **Responses:**
  - `200 OK`: New `{"access_token": "<jwt>", "token_type": "bearer", "session_id": "..."}`; older sessions/tokens are invalidated
  - `401 Unauthorized`: Current password is incorrect
  - `422 Unprocessable Entity`: New password matches current password or violates length `12..128`

## Domains (`/api/v1/domains`)

Domain labels must match `^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$` (case-normalized to lowercase). Accounts currently have a 5-domain reservation quota.

### `POST /api/v1/domains/validate`
- **Access:** Public
- **Request body:** `{"name": "my-portfolio"}`
- **Response (`200 OK`):**
  ```json
  {
    "name": "my-portfolio",
    "valid": true,
    "reserved": false,
    "availability": "not_checked",
    "provisioning_enabled": false
  }
  ```

### `GET /api/v1/domains/availability?name=<label>`
- **Access:** Public
- **Response (`200 OK`):**
  ```json
  {
    "name": "my-portfolio",
    "available": true,
    "reserved": false,
    "scope": "local_registry",
    "dns_active": false
  }
  ```

### `POST /api/v1/domains`
- **Access:** Bearer JWT required
- **Request body:** `{"name": "my-portfolio"}`
- **Responses:**
  - `201 Created`: `{"id": 1, "name": "my-portfolio", "status": "reserved", "dns_active": false, "created_at": "..."}`
  - `409 Conflict`: Reserved name, already claimed, or 5-domain quota reached

### `GET /api/v1/domains`
- **Access:** Bearer JWT required
- **Response (`200 OK`):** Array of owned domain objects ordered by `id`.

### `GET /api/v1/domains/{domain_id}`
- **Access:** Domain owner only
- **Response (`200 OK`):** Domain details including `record_count`, `pending_changes`, and `sync_errors`.

### `DELETE /api/v1/domains/{domain_id}`
- **Access:** Domain owner only
- **Responses:**
  - `204 No Content`: Reservation released
  - `404 Not Found`: Domain missing or not owned by caller
  - `409 Conflict`: Domain still has stored DNS records or pending deletion tombstones

## DNS Configuration (`/api/v1/domains/{domain_id}/dns`)

Supported record types: `A`, `AAAA`, `CNAME`, `TXT`, `MX`, `CAA`, `SRV` (TTL `60..86400` seconds). Multiple values per type are supported for all non-CNAME types; `CNAME` allows a single value and cannot coexist with other non-deleted record types.

### `POST /api/v1/domains/{domain_id}/dns/preview`
- **Access:** Domain owner only
- **Request body:** `{"type": "CNAME", "value": "example.org", "ttl": 300}`
- **Response (`200 OK`):** Non-mutating PowerDNS RRset preview (`{"rrset": {...}, "applied": false, "mode": "preview"}`).

### `GET /api/v1/domains/{domain_id}/dns/records`
- **Access:** Domain owner only
- **Response (`200 OK`):** Array of `{"id": 1, "type": "A", "value": "8.8.8.8", "ttl": 300, "status": "pending" | "sync_error" | "applied_to_server", "deleted": false, "sync_error": null, "last_synced_at": null, "created_at": "...", "updated_at": "..."}`.

### `POST /api/v1/domains/{domain_id}/dns/records` & `PUT /api/v1/domains/{domain_id}/dns/records`
- **Access:** Domain owner only
- `POST` creates a new record (or restores an identical deleted record), rejecting duplicate `(type, value)` with `409`.
- `PUT` saves/updates a record (supports optional `record_id` for editing a specific record) and records a `dns_record_history` entry.
- **Responses:**
  - `201` / `200`: Saved desired record
  - `409 Conflict`: Duplicate record or `CNAME` coexistence violation
  - `422 Unprocessable Entity`: Invalid value (`A`/`AAAA` public unicast, self-CNAME, printable ASCII `TXT`, `MX` `<priority> <hostname>`, `CAA` `<flags> <tag> <value>`, `SRV` `<priority> <weight> <port> <target>`)

### `PATCH /api/v1/domains/{domain_id}/dns/records/{record_id}` & `POST /api/v1/domains/{domain_id}/dns/records/{record_id}/retry`
- **Access:** Domain owner only
- `PATCH` updates/restores an individual record by ID; `POST .../retry` clears `sync_error` and re-queues `dirty=true`.

### `DELETE /api/v1/domains/{domain_id}/dns/records/{target}`
- **Access:** Domain owner only
- Accepts either a numeric `record_id` (deletes that individual record) or a record type string (marks all records of that type for deletion).

### `GET /api/v1/domains/{domain_id}/dns/history?offset=0&limit=25`
- **Access:** Domain owner only
- Returns recent configuration and synchronization history entries for the domain.

## Developer Tools (`/api/v1/tools`)

### `POST /api/v1/tools/names`
- **Access:** Public
- **Request body:**
  ```json
  {
    "keywords": "portfolio studio",
    "style": "modern",
    "max_length": 24,
    "include_hyphens": true,
    "available_only": false,
    "limit": 16
  }
  ```
  Supported styles: `modern`, `professional`, `minimal`, `startup`, `developer`, `creative`.
- **Response (`200 OK`):** Rule-based name suggestions (up to 24) checked against the local `domains` table.

### `GET /api/v1/tools/hosting-templates` & `POST /api/v1/tools/hosting-templates/preview`
- `GET` returns structured provider templates for `vercel`, `netlify`, `github_pages`, and `render`.
- `POST` (owner-only) validates a provider target against provider suffix rules and returns a non-mutating RRset preview.

### `GET /api/v1/tools/dns-health/{domain_id}`
- **Access:** Domain owner only
- **Response (`200 OK`):** Stored-configuration validation across all 7 record types, CNAME conflict check, sync states, and recommendations (`public_resolution`, `tls`, and `connectivity` remain `"not_checked"`).

### `POST /api/v1/tools/diagnostics/probe`
- **Access:** Domain owner only
- **Request body:** `{"domain_id": 1, "target_url": "https://example.org"}`
- Validates HTTPS-only targets against SSRF rules (blocking private/loopback/link-local/metadata IPs, CGNAT, non-443 ports, and DNS rebinding). Remains disabled (`"status": "disabled"`) unless `LIVE_DIAGNOSTICS_ENABLED=true`.

### `GET /api/v1/tools/workspace-summary`
- **Access:** Bearer JWT required
- **Response (`200 OK`):** Owner-scoped summary of reservations, quota, configured domains, pending changes/deletions, record type counts, and up to 5 recent reservations.

## Abuse Reporting (`/api/v1/abuse`)

### `POST /api/v1/abuse/reports`
- **Access:** Bearer JWT required
- **Request body:** `{"name": "target-label", "reason": "At least 10 characters..."}`
- **Responses:**
  - `201 Created`: `{"id": 1, "status": "open"}`
  - `404 Not Found`: Target domain not in local registry
  - `409 Conflict`: Reporter already has an open report for this name
  - `429 Too Many Requests`: Account limit of 10 open reports reached

## Administrator Console (`/api/v1/admin`)

All `/api/v1/admin/*` endpoints require `user.is_admin == true` (`403 Forbidden` otherwise).

### `GET /api/v1/admin/stats`
- Returns `users`, `active_users`, `suspended_users`, `domains`, `suspended_domains`, `live_dns` (`0`), and `open_reports`.

### `GET /api/v1/admin/users?offset=0&limit=50&q=&role=all&status=all`
- Paginated user list (`id`, `email`, `display_name`, `is_admin`, `is_active`, `email_verified`, `created_at`), never exposing `password_hash`. Legacy users without recorded signup timestamps return `created_at: null`.

### `GET /api/v1/admin/users/{user_id}`
- Returns detailed user account information, owned domains, active session count, and user-specific audit history.

### `PATCH /api/v1/admin/users/{user_id}/status`
- Activates or suspends a user account (`{"is_active": false, "note": "..."}`), revoking active sessions on suspension and recording an `AuditEvent`. Prevents self-suspension and suspension of the last active administrator (`409`).

### `GET /api/v1/admin/domains?offset=0&limit=50&q=&status=all`
- Paginated domain registry joined with `owner_email`, `created_at`, and `suspended` moderation status.

### `PATCH /api/v1/admin/domains/{domain_id}/moderation`
- Suspends or restores a domain (`{"suspended": true, "reason": "..."}`), blocking DNS mutations while suspended and recording an `AuditEvent`.

### `GET /api/v1/admin/analytics?days=30`
- Supports `days` in `7..90`. Returns daily UTC reservation counts, monthly reservation counts, daily signup counts for users with recorded `created_at`, `unknown_signup_dates_count`, `pending_records`, `pending_deletions`, `sync_errors`, `recent_sync_errors`, and `open_reports`.

### `GET /api/v1/admin/export/{registry}`
- Streams CSV (`registry` in `users` or `domains`) with `Cache-Control: no-store` and spreadsheet formula-injection neutralization (`csv_cell`).

### `GET /api/v1/admin/reports?offset=0&limit=50&status=all`
- Paginated abuse reports ordered newest first with optional status filter.

### `PATCH /api/v1/admin/reports/{report_id}`
- Transitions an `open` report to `reviewed` or `dismissed` and writes an `AuditEvent`.

### `GET /api/v1/admin/audit?offset=0&limit=50&action=`
- Paginated moderation and admin audit events ordered newest first with actor email and optional action filter.

## Billing & Subscriptions (`/api/v1/billing`)

Payment processing is disabled by default (`BILLING_PROVIDER=disabled`, `BILLING_ENFORCE_PLAN_QUOTAS=false`), and the 5-domain preview quota remains preserved for all accounts.

### `GET /api/v1/billing/plans`
- **Access:** Public
- **Response (`200 OK`):** Proposed plans (`free`, `pro`, `business`), `payments_enabled: false`, `provider: "disabled"`, and `preview_quota_preserved: 5`.

### `GET /api/v1/billing/subscription`
- **Access:** Bearer JWT required
- **Response (`200 OK`):** Current plan, `status` (`preview_free`), `effective_domain_quota` (5 in preview), `proposed_domain_quota`, `domains_used`, `domains_remaining`, and `payments_enabled`.

### `GET /api/v1/billing/history?offset=0&limit=25`
- **Access:** Bearer JWT required
- **Response (`200 OK`):** Paginated billing records for the current user (`records: []` while billing is disabled).

### `POST /api/v1/billing/plan-change`
- **Access:** Bearer JWT required
- **Request body:** `{"plan_code": "pro", "action": "upgrade"}`
- **Responses:**
  - `503 Service Unavailable`: Payment processing is disabled (`BILLING_PROVIDER=disabled`); never grants paid entitlements directly.
  - `200 OK`: When a payment provider is explicitly configured, returns a provider checkout session payload (`status: "checkout_required"`).

### `POST /api/v1/billing/webhook/{provider_name}`
- **Access:** Provider-signed webhook
- **Responses:**
  - `503 Service Unavailable`: Webhooks disabled when `BILLING_PROVIDER=disabled`
  - `400 Bad Request`: Signature verification failed
  - `200 OK`: Idempotently processes lifecycle/invoice events (`processed` or `duplicate_ignored`)

## Notifications & Activity History

### `GET /api/v1/notifications?offset=0&limit=20&unread_only=false`
- **Access:** Bearer JWT required
- Returns `unread_count` and paginated persistent notifications for the authenticated user.

### `POST /api/v1/notifications/{notification_id}/read` & `POST /api/v1/notifications/read-all`
- **Access:** Bearer JWT required
- Marks one owned notification or all unread notifications for the user as read.

### `GET /api/v1/activity?offset=0&limit=25&category=all`
- **Access:** Bearer JWT required
- Returns ownership-scoped activity events (`category` in `all`, `domain`, `dns`, `security`, `api`).

## Developer API Keys & Scoped Developer API

### `GET /api/v1/developer/keys`, `POST /api/v1/developer/keys`, `DELETE /api/v1/developer/keys/{key_id}`
- **Access:** Bearer JWT required (Developer API keys cannot manage keys)
- Creates/lists/revokes API keys (`nxk_...`). Only a SHA-256 digest is stored; the plaintext key is returned once upon creation. Scopes: `domains:read`, `domains:write`, `dns:read`, `dns:write`, `tools:read`.

### Developer API (`/api/v1/dev/*`)
- **Access:** `X-API-Key: nxk_...` header (60 requests / 60s per key). Developer keys never grant admin, billing, or password-management access.
- `GET /api/v1/dev/whoami` — Key metadata and scopes
- `GET /api/v1/dev/availability?name=<label>` (`tools:read` or `domains:read`)
- `GET /api/v1/dev/domains` (`domains:read`) & `POST /api/v1/dev/domains` (`domains:write`)
- `GET /api/v1/dev/domains/{domain_id}/dns` (`dns:read`) & `POST /api/v1/dev/domains/{domain_id}/dns` (`dns:write`)
