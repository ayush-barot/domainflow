"""Operator-only Cloudflare adapter. Never adopt or overwrite unmanaged records."""
import re
import httpx
from dns import fqdn

MARKER = "nexora-managed-v1"

class CloudflareDNSClient:
    def __init__(self, token, zone_id, zone, transport=None):
        if not token or not re.fullmatch(r"[a-fA-F0-9]{32}", zone_id):
            raise ValueError("Cloudflare token and zone ID required")
        self.zone = fqdn(zone)
        self.path = "zones/" + zone_id
        self.client = httpx.Client(base_url="https://api.cloudflare.com/client/v4/",
            headers={"Authorization": "Bearer " + token}, timeout=10,
            follow_redirects=False, trust_env=False, transport=transport)

    def close(self):
        self.client.close()

    def request(self, method, path, **kwargs):
        response = self.client.request(method, path, **kwargs)
        response.raise_for_status()
        result = response.json()
        if result.get("success") is not True:
            raise RuntimeError("Cloudflare API rejected request")
        return result

    def verify_zone(self):
        zone = self.request("GET", self.path)["result"]
        if fqdn(zone["name"]) != self.zone or zone.get("status") != "active":
            raise ValueError("Cloudflare zone must match configured active parent")

    def apply(self, rrsets):
        self.verify_zone()
        owners = {fqdn(rr["name"]) for rr in rrsets}
        if len(owners) != 1:
            raise ValueError("One managed owner per batch required")
        owner = owners.pop()
        suffix = "." + self.zone
        if not owner.endswith(suffix) or "." in owner[:-len(suffix)]:
            raise ValueError("Only direct child names may be managed")
        kinds = {rr["type"] for rr in rrsets}
        # Phase one deliberately supports only straightforward address/alias records.
        if not kinds <= {"A", "AAAA", "CNAME"}:
            raise ValueError("Cloudflare phase one supports A, AAAA and CNAME only")
        path = self.path + "/dns_records"
        existing = []
        page = 1
        while True:
            result = self.request("GET", path, params={"name.exact": owner.rstrip("."), "page": page, "per_page": 100})
            existing.extend(result["result"])
            if page >= result["result_info"]["total_pages"]:
                break
            page += 1
            if page > 100:
                raise ValueError("Too many existing records")
        if any(fqdn(r["name"]) != owner or r.get("comment") != MARKER for r in existing):
            raise ValueError("Unmanaged DNS record conflict; operator review required")
        deletes, posts = [], []
        for rr in rrsets:
            kind = rr["type"]
            if rr["changetype"] not in {"REPLACE", "DELETE"}:
                raise ValueError("Unsupported operation")
            current = [r for r in existing if r["type"] == kind]
            desired = set()
            if rr["changetype"] == "REPLACE":
                desired = {r["content"].rstrip(".") if kind == "CNAME" else r["content"] for r in rr["records"]}
            matched = set()
            for r in current:
                value = r["content"].rstrip(".") if kind == "CNAME" else r["content"]
                if value in desired and value not in matched and r["ttl"] == rr["ttl"] and not r.get("proxied"):
                    matched.add(value)
                else:
                    deletes.append({"id": r["id"]})
            for value in sorted(desired - matched):
                posts.append({"name": owner.rstrip("."), "type": kind, "content": value,
                              "ttl": rr["ttl"], "proxied": False, "comment": MARKER})
        if deletes or posts:
            self.request("POST", path + "/batch", json={"deletes": deletes, "posts": posts})
