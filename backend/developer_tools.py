import ipaddress
import os
import re
import socket
import ssl
from typing import Any, Callable, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import current_user
from db import DNSRecord, Domain, User, get_db
from dns import RecordRequest, SUPPORTED_TYPES, build_rrset, fqdn
from domains import RESERVED
from records import owned

router = APIRouter(prefix="/api/v1/tools", tags=["developer tools"])


class SSRFError(ValueError):
    """Raised when a target host, IP, URL, or protocol violates SSRF safety rules."""


class NamingRequest(BaseModel):
    keywords: str = Field(min_length=1, max_length=160)
    style: Literal["modern", "professional", "minimal", "startup", "developer", "creative"] = "modern"
    max_length: int = Field(default=24, ge=4, le=63)
    include_hyphens: bool = True
    available_only: bool = False
    limit: int = Field(default=16, ge=1, le=24)


def candidates(body: NamingRequest) -> list[str]:
    words = re.findall(r"[a-z0-9]+", body.keywords.lower())[:6]
    suffixes = {
        "modern": ["nova", "flow", "grid", "lab"],
        "professional": ["studio", "works", "group", "hub"],
        "minimal": ["io", "one", "base", "core"],
        "startup": ["launch", "build", "forge", "spark"],
        "developer": ["dev", "code", "stack", "kit"],
        "creative": ["pixel", "craft", "wave", "bloom"],
    }[body.style]

    bases = []
    if len(words) >= 2:
        bases.append("".join(words[:2]))
        if body.include_hyphens:
            bases.append(f"{words[0]}-{words[1]}")
    bases.extend(words)

    result: list[str] = []
    for base in dict.fromkeys(bases):
        if not base:
            continue
        variants = [base, *[base + s for s in suffixes], *[s + base for s in suffixes]]
        if body.include_hyphens and "-" not in base:
            variants.extend([f"{base}-{s}" for s in suffixes])
        for name in variants:
            if (
                1 <= len(name) <= body.max_length
                and re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", name)
                and name not in RESERVED
                and name not in result
            ):
                result.append(name)
    return result[: body.limit * 2]


@router.post("/names")
def names(body: NamingRequest, db: Session = Depends(get_db)):
    options = candidates(body)
    taken = set(db.scalars(select(Domain.name).where(Domain.name.in_(options)))) if options else set()
    suggestions = [{"name": n, "available": n not in taken} for n in options]
    if body.available_only:
        suggestions = [s for s in suggestions if s["available"]]
    return {
        "method": "rule_based",
        "scope": "local_registry",
        "suggestions": suggestions[: body.limit],
    }


def validate_public_ip(raw_ip: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    addr = ipaddress.ip_address(raw_ip.split("%")[0])
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    cgnat = ipaddress.ip_network("100.64.0.0/10")
    if (
        not addr.is_global
        or addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or (isinstance(addr, ipaddress.IPv4Address) and addr in cgnat)
    ):
        raise SSRFError(f"Blocked non-public IP address: {raw_ip}")
    return addr


def resolve_and_validate_host(
    hostname: str,
    resolver: Callable[..., list[Any]] = socket.getaddrinfo,
) -> list[str]:
    clean = fqdn(hostname).rstrip(".")
    if clean in {"localhost", "metadata.google.internal"} or clean.endswith((".local", ".internal", ".localhost")):
        raise SSRFError("Blocked internal or metadata hostname")
    try:
        ipaddress.ip_address(clean)
        validate_public_ip(clean)
        return [clean]
    except ValueError as exc:
        if isinstance(exc, SSRFError):
            raise
    try:
        infos = resolver(clean, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise SSRFError(f"Hostname resolution failed: {exc}") from exc
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        raw_ip = sockaddr[0]
        validated = str(validate_public_ip(raw_ip))
        if validated not in ips:
            ips.append(validated)
    if not ips:
        raise SSRFError("No valid public addresses resolved")
    return ips


def validate_safe_https_url(url: str, resolver: Callable[..., list[Any]] = socket.getaddrinfo) -> tuple[str, list[str]]:
    parsed = urlsplit(url.strip())
    if parsed.scheme != "https":
        raise SSRFError("Only HTTPS URLs are permitted for diagnostic probes")
    if not parsed.hostname or parsed.username or parsed.password:
        raise SSRFError("Invalid URL authority")
    if parsed.port not in (None, 443):
        raise SSRFError("Only standard HTTPS port 443 is permitted")
    ips = resolve_and_validate_host(parsed.hostname, resolver=resolver)
    return parsed.hostname.lower(), ips


def execute_bounded_https_probe(
    hostname: str,
    validated_ips: list[str],
    transport=None,
) -> dict[str, Any]:
    """Perform a redirect-disabled, size-bounded HTTPS connectivity and TLS check."""
    max_bytes = 65536
    target_ip = validated_ips[0]
    url = f"https://{hostname}/"
    cert_subject = None
    if transport is None:
        ctx = ssl.create_default_context()
        with socket.create_connection((target_ip, 443), timeout=3.0) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as tls_sock:
                cert = tls_sock.getpeercert()
                if cert:
                    cert_subject = dict(x[0] for x in cert.get("subject", ()) if x)
    with httpx.Client(
        timeout=3.0,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    ) as client:
        with client.stream("GET", url, headers={"Host": hostname, "User-Agent": "Nexora-Diagnostics/1.0"}) as res:
            read_bytes = 0
            for chunk in res.iter_bytes():
                read_bytes += len(chunk)
                if read_bytes > max_bytes:
                    break
            return {
                "status": "checked",
                "public_resolution": "resolved",
                "resolved_ips": validated_ips,
                "tls": "valid" if cert_subject is not None or transport is not None else "unknown",
                "cert_common_name": cert_subject.get("commonName") if cert_subject else None,
                "connectivity": "reachable" if res.status_code < 500 else "server_error",
                "http_status": res.status_code,
            }


class ProbeRequest(BaseModel):
    domain_id: int
    target_url: str | None = Field(default=None, max_length=253)


HOSTING_TEMPLATES = {
    "vercel": {
        "id": "vercel",
        "name": "Vercel",
        "docs_url": "https://vercel.com/docs/domains/set-up-custom-domain",
        "record_type": "CNAME",
        "ttl": 300,
        "target_suffix": "",
        "placeholder": "cname.vercel-dns.com",
        "steps": [
            "Obtain a publicly delegated hostname from the operator.",
            "Open your Vercel project's Settings -> Domains and add the exact assigned hostname.",
            "Use the project-specific CNAME target shown by Vercel.",
        ],
    },
    "netlify": {
        "id": "netlify",
        "name": "Netlify",
        "docs_url": "https://docs.netlify.com/manage/domains/configure-domains/configure-external-dns/",
        "record_type": "CNAME",
        "ttl": 300,
        "target_suffix": ".netlify.app",
        "placeholder": "your-site.netlify.app",
        "steps": [
            "Obtain a publicly delegated hostname from the operator.",
            "Open Domain management in Netlify, add the hostname, and inspect Pending DNS verification.",
            "Use the exact site hostname ending in .netlify.app.",
        ],
    },
    "github_pages": {
        "id": "github_pages",
        "name": "GitHub Pages",
        "docs_url": "https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site",
        "record_type": "CNAME",
        "ttl": 300,
        "target_suffix": ".github.io",
        "placeholder": "your-account.github.io",
        "steps": [
            "Verify domain ownership in GitHub before publication.",
            "Set the custom domain in the repository's Pages settings.",
            "Use your account or organization hostname ending in .github.io, not the repository path.",
        ],
    },
    "render": {
        "id": "render",
        "name": "Render",
        "docs_url": "https://render.com/docs/custom-domains",
        "record_type": "CNAME",
        "ttl": 300,
        "target_suffix": ".onrender.com",
        "placeholder": "your-service.onrender.com",
        "steps": [
            "Obtain a publicly delegated hostname from the operator.",
            "Open your Render service's Settings -> Custom Domains and add the hostname.",
            "Use the service-specific target ending in .onrender.com.",
        ],
    },
}


class HostingTemplatePreviewRequest(BaseModel):
    provider: Literal["vercel", "netlify", "github_pages", "render"]
    domain_id: int
    target: str = Field(min_length=3, max_length=253)


@router.get("/hosting-templates")
def hosting_templates():
    return {"providers": list(HOSTING_TEMPLATES.values()), "public_dns_active": False}


@router.post("/hosting-templates/preview")
def preview_hosting_template(
    body: HostingTemplatePreviewRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    domain = owned(db, user, body.domain_id)
    tpl = HOSTING_TEMPLATES[body.provider]
    target = body.target.strip().lower().rstrip(".")
    if tpl["target_suffix"] and not target.endswith(tpl["target_suffix"]):
        raise HTTPException(422, f"{tpl['name']} target must end with {tpl['target_suffix']}")
    try:
        rrset = build_rrset(
            domain.name,
            os.getenv("DNS_PARENT_ZONE", "domainflow.test"),
            RecordRequest(type=tpl["record_type"], value=target, ttl=tpl["ttl"]),
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"provider": tpl["id"], "rrset": rrset, "applied": False, "verification": "not_verified"}


@router.get("/dns-health/{domain_id}")
def dns_health(domain_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    domain = owned(db, user, domain_id)
    rows = list(db.scalars(select(DNSRecord).where(DNSRecord.domain_id == domain_id).order_by(DNSRecord.kind, DNSRecord.id)))
    live = [r for r in rows if not r.deleted]
    conflict = any(r.kind == "CNAME" for r in live) and len(live) > 1
    checks = []
    for row in rows:
        valid = True
        try:
            build_rrset(
                domain.name,
                os.getenv("DNS_PARENT_ZONE", "domainflow.test"),
                RecordRequest(type=row.kind, value=row.value, ttl=row.ttl),
            )
        except ValueError:
            valid = False
        status = (
            "deletion_pending"
            if row.deleted
            else "sync_error"
            if row.sync_error
            else "pending_sync"
            if row.dirty
            else "accepted_by_server"
        )
        checks.append(
            {
                "id": row.id,
                "type": row.kind,
                "value": row.value,
                "valid": valid,
                "status": status,
                "sync_error": row.sync_error,
            }
        )
    recommendations = []
    if not live:
        recommendations.append("Add a hosting record when you have a verified target.")
    if conflict:
        recommendations.append("Remove conflicting records before using CNAME.")
    if any(not c["valid"] for c in checks):
        recommendations.append("Review invalid stored record values and TTLs.")
    if any(r.sync_error for r in rows):
        recommendations.append("Review synchronization errors and retry pending records.")
    if any(r.dirty for r in rows):
        recommendations.append("Operator synchronization is required for pending changes.")
    return {
        "name": domain.name,
        "scope": "stored_configuration",
        "public_resolution": "not_checked",
        "tls": "not_checked",
        "connectivity": "not_checked",
        "live_diagnostics_enabled": os.getenv("LIVE_DIAGNOSTICS_ENABLED", "false").lower() == "true",
        "conflict": conflict,
        "checks": checks,
        "recommendations": recommendations,
    }


@router.post("/diagnostics/probe")
def diagnostics_probe(
    body: ProbeRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    domain = owned(db, user, body.domain_id)
    zone = os.getenv("DNS_PARENT_ZONE", "domainflow.test").strip().lower().rstrip(".")
    target_url = body.target_url or f"https://{domain.name}.{zone}/"
    try:
        hostname, ips = validate_safe_https_url(target_url)
    except SSRFError as exc:
        raise HTTPException(422, str(exc))
    if os.getenv("LIVE_DIAGNOSTICS_ENABLED", "false").lower() != "true":
        return {
            "status": "disabled",
            "hostname": hostname,
            "public_resolution": "not_checked",
            "tls": "not_checked",
            "connectivity": "not_checked",
            "detail": "Live public DNS/TLS probes are disabled while public DNS publishing is inactive.",
        }
    return execute_bounded_https_probe(hostname, ips)


@router.get("/workspace-summary")
def workspace_summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import func
    from billing import get_entitlements
    from db import ActivityEvent, ApiKey, Notification

    ent = get_entitlements(db, user)
    quota = ent["effective_domain_quota"]
    domains = list(db.scalars(select(Domain).where(Domain.owner_id == user.id).order_by(Domain.created_at.desc(), Domain.id.desc())))
    records = list(
        db.scalars(select(DNSRecord).join(Domain, DNSRecord.domain_id == Domain.id).where(Domain.owner_id == user.id))
    )
    cutoff_30d = datetime.now(timezone.utc) - timedelta(days=30)
    activity_30d = (
        db.scalar(
            select(func.count())
            .select_from(ActivityEvent)
            .where(ActivityEvent.user_id == user.id, ActivityEvent.created_at >= cutoff_30d)
        )
        or 0
    )
    unread_notifications = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        )
        or 0
    )
    active_api_keys = (
        db.scalar(
            select(func.count())
            .select_from(ApiKey)
            .where(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None))
        )
        or 0
    )
    total_api_usage = (
        db.scalar(select(func.coalesce(func.sum(ApiKey.usage_count), 0)).where(ApiKey.user_id == user.id)) or 0
    )
    return {
        "reservations": len(domains),
        "quota": quota,
        "remaining": max(0, quota - len(domains)),
        "configured_domains": len({r.domain_id for r in records if not r.deleted}),
        "pending_changes": sum(1 for r in records if r.dirty),
        "pending_deletions": sum(1 for r in records if r.deleted),
        "record_types": {kind: sum(1 for r in records if r.kind == kind and not r.deleted) for kind in SUPPORTED_TYPES},
        "recent_reservations": [{"name": d.name, "created_at": d.created_at} for d in domains[:5]],
        "activity_count_30d": int(activity_30d),
        "unread_notifications": int(unread_notifications),
        "active_api_keys": int(active_api_keys),
        "total_api_usage": int(total_api_usage),
        "scope": "current_owned_registry",
        "public_dns_verified": False,
    }
