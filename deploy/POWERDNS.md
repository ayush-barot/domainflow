# Authoritative DNS deployment (operator only)

PowerDNS is a separate service from the web application. Use a supported PowerDNS Authoritative release and its matching database schema. Create a dedicated delegated child zone on authoritative servers you control. Enable the HTTP API only on loopback or a restricted management network; never expose TCP 8081 to the public. Allow public UDP/TCP 53 only on the authoritative DNS service, disable recursion, and configure redundant authoritative nameservers.

The default Compose stack deliberately does not install PowerDNS or publish records. For an isolated integration environment, configure a separate authoritative server and zone, verify the API credentials and DNS responses, then run the reconciliation script with explicit publishing permission from a trusted operator environment that can reach both databases and DNS management API. Do not enable public user publishing until security and integration checks pass.

Reference: https://docs.powerdns.com/authoritative/


## Launch gates and operator handoff

Keep the Vercel portal, PostgreSQL and authoritative DNS operator separate. Do not delegate a zone until its owner explicitly authorizes public subdomain allocation.

| Component | Required before launch |
| --- | --- |
| Portal | HTTPS, authenticated staging verification, public-mode preflight |
| Registry | Isolated database, backup and migration/rollback drill |
| Authoritative DNS | Dedicated child zone, redundant nameservers, public TCP/UDP 53, restricted management API |
| Operator | Separate credentials and publishing process; validate and reconcile only owned names |
| Abuse response | Reviewed suspension and removal workflow, contact and acceptable-use policy |
| Commercial | Explicit approval, billing provider configuration and verified webhook lifecycle |

Read-only drift comparisons now distinguish missing or unexpected RRsets, count mismatches, same-count content mismatches, and TTL mismatches. Local values are formatted using the same record formatter as publishing. Equivalent but differently represented remote values may be reported as drift; review before any correction. This helper is not a scheduled monitor or live DNS verification.

No actual nameserver, parent zone, public DNS or payment provisioning is performed by this update. Test against a dedicated nonproduction PowerDNS zone before enabling any operator publishing. A Vercel portal hostname is not a delegated DNS namespace.

## Isolated authoritative integration test

The Nexora PowerDNS Integration workflow starts a temporary PowerDNS instance on a GitHub-hosted runner, using SQLite, a reserved .test zone, loopback-only API and DNS ports, and disposable credentials. It exercises the application reconciliation code and checks authoritative DNS answers with dig. It does not delegate a real zone, use Neon, or access production. A passing test is required before proceeding to real DNS infrastructure; it does not certify public delegation or redundancy.
