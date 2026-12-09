# Authoritative DNS deployment (operator only)

PowerDNS is a separate service from the web application. Use a supported PowerDNS Authoritative release and its matching database schema. Create a dedicated delegated child zone on authoritative servers you control. Enable the HTTP API only on loopback or a restricted management network; never expose TCP 8081 to the public. Allow public UDP/TCP 53 only on the authoritative DNS service, disable recursion, and configure redundant authoritative nameservers.

The default Compose stack deliberately does not install PowerDNS or publish records. For an isolated integration environment, configure a separate authoritative server and zone, verify the API credentials and DNS responses, then run the reconciliation script with explicit publishing permission from a trusted operator environment that can reach both databases and DNS management API. Do not enable public user publishing until security and integration checks pass.

Reference: https://docs.powerdns.com/authoritative/
