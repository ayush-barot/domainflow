# Cloudflare DNS operator integration (disabled by default)

GitHub/Cloudflare Pages connection does not grant DNS API permissions or provide a parent DNS zone. Keep Vercel and Neon in place. Use a dedicated operator-controlled active Cloudflare zone with permission for the intended service. No domain purchase or public delegation is performed by this change.

Phase one supports DNS-only A, AAAA and CNAME records. Other record types fail closed at the adapter; existing preview validation remains unchanged. Never enable public registration or publishing until all record types, abuse suspension, quotas, retries and real isolated zone tests pass.

Configure only in a trusted private operator environment:
- DNS_PROVIDER=cloudflare
- DNS_PARENT_ZONE=<owned active zone>
- CF_DNS_ZONE_ID=<zone ID>
- CF_DNS_API_TOKEN=<zone-scoped DNS Edit and Zone Read token>
- DNS_PUBLISH_ENABLED=false

Never share tokens in chat, GitHub source, frontend or public logs. The adapter checks the zone and direct child ownership scope and refuses any existing record without its management marker. Cloudflare batch changes are not atomic in global DNS propagation. The adapter is not a scheduler. Live tests and operator approval are required before enabling publishing. Do not switch an existing published zone between providers without a migration plan.

Official API: https://developers.cloudflare.com/dns/manage-dns-records/how-to/batch-record-changes/
