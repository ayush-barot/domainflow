# Self-hosted development and deployment

Requires Docker Engine with Compose v2 on a machine you control. Copy .env.example to .env, generate separate random secrets (use Python secrets.token_hex(32) for POSTGRES_PASSWORD so it is URL-safe), and set JWT_SECRET to a strong random value. Keep .env private.

Run docker compose config --quiet, then docker compose up --build. Open http://127.0.0.1:8080 on that machine. The database and API are not exposed on host ports. Publishing is disabled. Check docker compose ps and docker compose logs for errors. Back up the database volume regularly; never use docker compose down -v unless intentionally deleting the data.

## Public HTTPS (not activated)
Use a server with a reachable IP and a hostname you control. Set DNS for the portal hostname and install host Nginx and Certbot using supported OS packages. Initially configure an HTTP-only virtual host proxying to 127.0.0.1:8080, then obtain the certificate using Certbot's Nginx integration. After issuance, adapt nginx/domainflow.conf.example and validate with nginx -t before reloading. Configure automatic renewal and verify it with certbot renew --dry-run.

The container proxy currently derives the rate-limit address from its immediate peer. Behind host Nginx, configure a trusted real-IP policy for the specific host proxy before public use; do not trust arbitrary forwarded headers. Keep the application bound to loopback until security hardening and verification are complete. Do not publish the PowerDNS API. See POWERDNS.md for separate DNS infrastructure.

Portal TLS does not issue certificates for user subdomains; destination hosting providers must handle their own TLS and custom-domain configuration. No server, domain or certificate has been provisioned by these files.
