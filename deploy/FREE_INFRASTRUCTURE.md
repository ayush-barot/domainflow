# Zero-cost infrastructure candidates

Status: candidates only; no account, VM, domain or DNS delegation has been provisioned.

## Compute
Oracle Cloud Always Free is a candidate for a self-managed Linux VM running Docker Compose. Verify current regional capacity, account eligibility, instance and storage limits, public IP pricing and network charges before provisioning. Do not upgrade to paid resources without explicit operator approval. Idle free instances may be reclaimed; retain off-site backups.
Official documentation: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm

## Parent namespace
EU.org offers free domain delegations subject to review and its policy. Ask for explicit permission for a public subdomain registration platform before applying or provisioning names. Availability and approval are not guaranteed. A donated delegated zone from an existing domain owner is another option. Do not assume a free dynamic DNS hostname allows further delegation: deSEC's dedyn.io registration is suspended and external delegation is not supported.
Official links:
- https://nic.eu.org/policy.html
- https://nic.eu.org/register.html
- https://desec.io/signup?domainType=dynDNS

## Operator handoff
1. Create an eligible cloud account and provision a free-eligible Linux VM, if available.
2. Provide only its public IP and intended portal hostname; never send account passwords, API tokens or SSH private keys.
3. Stage the web stack on loopback using deploy/DEPLOYMENT.md. Access via SSH port forwarding.
4. Arrange a permitted delegated zone and redundant authoritative DNS; keep public DNS publication disabled until integration and security release gates pass.
5. Obtain portal TLS and verify backups, DNS, moderation and abuse response before launch.

A single free VM is a staging option, not a resilient public DNS service. No provider account or domain has been created. Free software does not guarantee free infrastructure.
