"""Fail-closed checks for an explicitly configured public deployment."""
import os
import re
from urllib.parse import urlsplit

def validate_public_config(env):
    secret = env.get("JWT_SECRET", "")
    if len(secret) < 64 or not re.fullmatch(r"[0-9a-fA-F]+", secret) or len(set(secret.lower())) < 8:
        raise ValueError("Public JWT_SECRET must be a securely generated 32-byte hex secret")
    zone = env.get("DNS_PARENT_ZONE", "").strip().lower().rstrip(".")
    labels = zone.split(".")
    if len(zone) > 253 or len(labels) < 2 or labels[-1] in {"test","example","invalid","localhost","local"} or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels):
        raise ValueError("Configure a real operator-controlled DNS parent zone")
    db = env.get("DATABASE_URL", "")
    if not db.startswith("postgresql+psycopg://"):
        raise ValueError("Public deployment requires PostgreSQL")
    if env.get("RATE_LIMIT_BACKEND", "").strip().lower() != "database":
        raise ValueError("Public deployment requires shared database rate limiting")
    if env.get("DNS_PUBLISH_ENABLED", "false") != "false":
        raise ValueError("Keep public API DNS publishing disabled; use a separate operator process")
    if env.get("PUBLIC_REGISTRATION_ENABLED", "false") != "false":
        raise ValueError("Open registration is not approved for public mode yet")

def main():
    try:
        validate_public_config(os.environ)
    except ValueError as exc:
        raise SystemExit(str(exc))
    print("Configuration checks passed; this is not a public launch approval")

if __name__ == "__main__":
    main()
