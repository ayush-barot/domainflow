import time
from collections import OrderedDict
from threading import Lock
from fastapi import Request
from starlette.responses import JSONResponse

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

limiter = RateLimiter()

async def protect(request: Request, call_next):
    path = request.url.path.rstrip("/")
    if path.startswith("/api/"):
        ip = request.client.host if request.client else "unknown"
        sensitive = path in (
            "/api/v1/auth/login",
            "/api/v1/auth/register",
            "/api/v1/auth/change-password",
            "/api/v1/auth/forgot-password",
            "/api/v1/auth/reset-password",
            "/api/v1/auth/verify-email/confirm",
        )
        group = "auth" if sensitive else "api"
        if not limiter.allow((ip, group), 10 if sensitive else 120):
            response = JSONResponse({"detail": "Too many requests"}, status_code=429, headers={"Retry-After": "60"})
        else:
            response = await call_next(request)
    else:
        response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response
