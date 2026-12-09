from collections import OrderedDict
import hashlib
import ipaddress
import os
from threading import Lock
import time

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from db import RateLimitBucket, get_engine


class RateLimiter:
    def __init__(self, capacity=10000):
        self.capacity = capacity
        self.buckets = OrderedDict()
        self.lock = Lock()

    def allow(self, key, limit, window=60):
        now = time.monotonic()
        with self.lock:
            start, count = self.buckets.get(key, (now, 0))
            if now - start >= window:
                self.buckets.pop(key, None)
                start, count = now, 0
            if key not in self.buckets and len(self.buckets) >= self.capacity:
                oldest = next(iter(self.buckets))
                if now - self.buckets[oldest][0] < window:
                    return False
                self.buckets.popitem(last=False)
            self.buckets[key] = (start, min(count + 1, limit + 1))
            return count < limit


class DatabaseRateLimiter:
    """Shared PostgreSQL/SQL-backed rate limiter for multi-worker and serverless deployments."""

    def __init__(self, database_url: str | None = None):
        self.database_url = database_url

    def _bucket_id(self, key) -> str:
        raw = "|".join(str(part) for part in key) if isinstance(key, tuple) else str(key)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def allow(self, key, limit, window=60) -> bool:
        url = self.database_url or os.environ.get("DATABASE_URL")
        if not url:
            return limiter.allow(key, limit, window)
        engine = get_engine(url)
        bucket_id = self._bucket_id(key)
        now = int(time.time())
        with Session(engine) as db:
            row = db.scalar(select(RateLimitBucket).where(RateLimitBucket.bucket_key == bucket_id).with_for_update())
            if row is None:
                db.add(RateLimitBucket(bucket_key=bucket_id, window_start=now, count=1))
                try:
                    db.commit()
                    return True
                except IntegrityError:
                    db.rollback()
                    row = db.scalar(select(RateLimitBucket).where(RateLimitBucket.bucket_key == bucket_id).with_for_update())
                    if row is None:
                        return False
            if now - row.window_start >= window:
                row.window_start = now
                row.count = 1
                db.commit()
                return True
            allowed = row.count < limit
            row.count = min(row.count + 1, limit + 1)
            db.commit()
            return allowed


limiter = RateLimiter()


def trusted_proxy_networks() -> list[ipaddress._BaseNetwork]:
    raw = os.getenv("TRUSTED_PROXY_IPS", "").strip()
    if not raw:
        return []
    networks = []
    for item in raw.split(","):
        token = item.strip()
        if not token:
            continue
        try:
            networks.append(ipaddress.ip_network(token, strict=False))
        except ValueError:
            continue
    return networks


def _is_trusted(ip_str: str, networks: list[ipaddress._BaseNetwork]) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return any(addr in net for net in networks)


def extract_client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    networks = trusted_proxy_networks()
    if not networks or not _is_trusted(peer, networks):
        return peer
    forwarded = request.headers.get("x-forwarded-for", "")
    if not forwarded:
        real_ip = request.headers.get("x-real-ip", "").strip()
        return real_ip or peer
    parts = [p.strip() for p in forwarded.split(",") if p.strip()]
    for candidate in reversed(parts):
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            return peer
        if not _is_trusted(candidate, networks):
            return candidate
    return parts[0] if parts else peer


def active_rate_limiter():
    backend = os.getenv("RATE_LIMIT_BACKEND", "memory").strip().lower()
    if backend == "database":
        return DatabaseRateLimiter()
    return limiter


def apply_security_headers(response, path: str):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


async def protect(request: Request, call_next):
    path = request.url.path.rstrip("/")
    if path.startswith("/api/"):
        ip = extract_client_ip(request)
        sensitive = path in (
            "/api/v1/auth/login",
            "/api/v1/auth/register",
            "/api/v1/auth/change-password",
            "/api/v1/auth/forgot-password",
            "/api/v1/auth/reset-password",
            "/api/v1/auth/verify-email/confirm",
        )
        group = "auth" if sensitive else "api"
        limit = 10 if sensitive else 120
        if not active_rate_limiter().allow((ip, group), limit):
            response = JSONResponse({"detail": "Too many requests"}, status_code=429, headers={"Retry-After": "60"})
        else:
            response = await call_next(request)
    else:
        response = await call_next(request)
    return apply_security_headers(response, path)
