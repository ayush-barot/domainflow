"""Development schema upgrade for the current known schema. Back up first."""
import os
from pathlib import Path
from sqlalchemy import inspect
from db import Base, get_engine

def main():
    engine = get_engine(os.environ["DATABASE_URL"])
    if engine.dialect.name != "postgresql":
        raise SystemExit("This migration command requires PostgreSQL")
    with engine.begin() as conn:
        conn.exec_driver_sql("SELECT pg_advisory_xact_lock(71928401)")
        if inspect(conn).has_table("users"):
            sql = (Path(__file__).parent / "migrations" / "001_admin_role.sql").read_text()
            conn.exec_driver_sql(sql)
        Base.metadata.create_all(conn)
        conn.exec_driver_sql((Path(__file__).parent / "migrations" / "002_abuse_lookup_index.sql").read_text())
        conn.exec_driver_sql((Path(__file__).parent / "migrations" / "003_billing_foundations.sql").read_text())
        conn.exec_driver_sql((Path(__file__).parent / "migrations" / "004_auth_lifecycle.sql").read_text())
        conn.exec_driver_sql((Path(__file__).parent / "migrations" / "005_advanced_dns.sql").read_text())
        conn.exec_driver_sql((Path(__file__).parent / "migrations" / "006_admin_moderation.sql").read_text())
        conn.exec_driver_sql((Path(__file__).parent / "migrations" / "007_security_rate_limits.sql").read_text())
        conn.exec_driver_sql((Path(__file__).parent / "migrations" / "008_phase8_workspace_api.sql").read_text())
    print("Known development schema initialized or upgraded")

if __name__ == "__main__":
    main()
