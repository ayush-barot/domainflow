"""Development schema upgrade for the current known schema. Back up first."""
import os
from pathlib import Path
from sqlalchemy import inspect
from db import Base, get_engine

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def split_sql_statements(sql_text: str) -> list[str]:
    lines = [line for line in sql_text.splitlines() if not line.lstrip().startswith("--")]
    cleaned = "\n".join(lines)
    return [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]


def apply_sql_file(conn, filename: str) -> None:
    sql_text = (MIGRATIONS_DIR / filename).read_text(encoding="utf-8")
    for stmt in split_sql_statements(sql_text):
        conn.exec_driver_sql(stmt)


def main():
    engine = get_engine(os.environ["DATABASE_URL"])
    if engine.dialect.name != "postgresql":
        raise SystemExit("This migration command requires PostgreSQL")
    with engine.begin() as conn:
        conn.exec_driver_sql("SELECT pg_advisory_xact_lock(71928401)")
        if inspect(conn).has_table("users"):
            apply_sql_file(conn, "001_admin_role.sql")
        Base.metadata.create_all(conn)
        for filename in (
            "002_abuse_lookup_index.sql",
            "003_billing_foundations.sql",
            "004_auth_lifecycle.sql",
            "005_advanced_dns.sql",
            "006_admin_moderation.sql",
            "007_security_rate_limits.sql",
            "008_phase8_workspace_api.sql",
        ):
            apply_sql_file(conn, filename)
    print("Known development schema initialized or upgraded")


if __name__ == "__main__":
    main()
