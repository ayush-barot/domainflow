"""Genuine Nexora Developer CLI communicating with /api/v1/dev/* endpoints."""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Sequence

import httpx


class CliError(RuntimeError):
    """Raised when the Nexora API returns an error or connection fails."""


def build_client(base_url: str, api_key: str, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    clean_base = base_url.rstrip("/")
    return httpx.Client(
        base_url=clean_base,
        headers={
            "X-API-Key": api_key,
            "Accept": "application/json",
            "User-Agent": "Nexora-CLI/1.0",
        },
        timeout=15.0,
        transport=transport,
    )


def call_api(client: httpx.Client, method: str, path: str, **kwargs: Any) -> Any:
    try:
        res = client.request(method, path, **kwargs)
    except httpx.HTTPError as exc:
        raise CliError(f"Connection error: {exc}") from exc
    if res.status_code >= 400:
        detail = None
        try:
            payload = res.json()
            detail = payload.get("detail") if isinstance(payload, dict) else None
        except ValueError:
            detail = None
        raise CliError(f"HTTP {res.status_code}: {detail or res.text or 'Request failed'}")
    if res.status_code == 204:
        return None
    return res.json()


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nexora", description="Nexora Developer API CLI")
    parser.add_argument("--url", default=os.environ.get("NEXORA_API_URL", "http://127.0.0.1:8000"), help="Base Nexora API URL")
    parser.add_argument("--api-key", default=os.environ.get("NEXORA_API_KEY", ""), help="Nexora Developer API key (nxk_...)")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print raw JSON output")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("whoami", help="Verify API key identity and scopes")

    p_check = sub.add_parser("check", help="Check local registry availability for a domain label")
    p_check.add_argument("name", help="Domain label to check")

    p_domains = sub.add_parser("domains", help="Manage owned domains")
    dom_sub = p_domains.add_subparsers(dest="domains_cmd", required=True)
    dom_sub.add_parser("list", help="List owned domain reservations")
    p_res = dom_sub.add_parser("reserve", help="Reserve an available domain label")
    p_res.add_argument("name", help="Domain label to reserve")

    p_dns = sub.add_parser("dns", help="Manage desired DNS records")
    dns_sub = p_dns.add_subparsers(dest="dns_cmd", required=True)
    p_dns_list = dns_sub.add_parser("list", help="List DNS records for a domain")
    p_dns_list.add_argument("domain_id", type=int)
    p_dns_add = dns_sub.add_parser("add", help="Add a desired DNS record")
    p_dns_add.add_argument("domain_id", type=int)
    p_dns_add.add_argument("--type", required=True, choices=["A", "AAAA", "CNAME", "TXT", "MX", "CAA", "SRV"])
    p_dns_add.add_argument("--value", required=True)
    p_dns_add.add_argument("--ttl", type=int, default=300)

    return parser


def run_cli(
    argv: Sequence[str] | None = None,
    transport: httpx.BaseTransport | None = None,
    stdout: Any = None,
    stderr: Any = None,
) -> int:
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    parser = create_parser()
    args = parser.parse_args(argv)

    if not args.api_key:
        print("Error: --api-key or NEXORA_API_KEY is required.", file=err)
        return 2

    try:
        with build_client(args.url, args.api_key, transport=transport) as client:
            if args.command == "whoami":
                data = call_api(client, "GET", "/api/v1/dev/whoami")
            elif args.command == "check":
                data = call_api(client, "GET", "/api/v1/dev/availability", params={"name": args.name})
            elif args.command == "domains":
                if args.domains_cmd == "list":
                    data = call_api(client, "GET", "/api/v1/dev/domains")
                else:
                    data = call_api(client, "POST", "/api/v1/dev/domains", json={"name": args.name})
            elif args.command == "dns":
                if args.dns_cmd == "list":
                    data = call_api(client, "GET", f"/api/v1/dev/domains/{args.domain_id}/dns")
                else:
                    data = call_api(
                        client,
                        "POST",
                        f"/api/v1/dev/domains/{args.domain_id}/dns",
                        json={"type": args.type, "value": args.value, "ttl": args.ttl},
                    )
            else:
                parser.error("Unknown command")
                return 2
    except CliError as exc:
        print(f"Error: {exc}", file=err)
        return 1

    if args.as_json:
        print(json.dumps(data, indent=2), file=out)
        return 0

    if isinstance(data, list):
        if not data:
            print("No items found.", file=out)
        else:
            for item in data:
                print(json.dumps(item), file=out)
    else:
        for k, v in data.items():
            print(f"{k}: {v}", file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli())
