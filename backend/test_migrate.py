from pathlib import Path
from sqlalchemy import create_mock_engine
import migrate
from db import Base


def test_migration_files_parse_cleanly():
    files = sorted((Path(__file__).parent / "migrations").glob("*.sql"))
    assert [f.name for f in files] == [
        "001_admin_role.sql",
        "002_abuse_lookup_index.sql",
        "003_billing_foundations.sql",
        "004_auth_lifecycle.sql",
        "005_advanced_dns.sql",
        "006_admin_moderation.sql",
        "007_security_rate_limits.sql",
        "008_phase8_workspace_api.sql",
    ]
    for f in files:
        stmts = migrate.split_sql_statements(f.read_text(encoding="utf-8"))
        assert len(stmts) >= 1, f"No SQL statements in {f.name}"
        assert all(not s.startswith("--") for s in stmts)


def test_postgres_plans_ddl_and_003_insert_are_compatible():
    ddl_statements = []

    def capture(sql, *multiparams, **params):
        ddl_statements.append(str(sql.compile(dialect=mock_engine.dialect)))

    mock_engine = create_mock_engine("postgresql+psycopg://", capture)
    Base.metadata.create_all(mock_engine)

    plans_ddl = next(s for s in ddl_statements if "CREATE TABLE plans" in s)
    assert "created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL" in plans_ddl

    sql_003 = (Path(__file__).parent / "migrations" / "003_billing_foundations.sql").read_text(encoding="utf-8")
    stmts = migrate.split_sql_statements(sql_003)
    insert_stmt = next(s for s in stmts if s.upper().startswith("INSERT INTO PLANS"))
    assert "created_at" in insert_stmt and "NOW()" in insert_stmt


def test_migrate_main_executes_all_migrations_on_fresh_and_existing_postgres(monkeypatch):
    executed: list[str] = []

    class FakeConn:
        def __init__(self, has_users: bool):
            self.has_users = has_users

        def exec_driver_sql(self, sql: str):
            executed.append(sql)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class FakeEngine:
        class dialect:
            name = "postgresql"

        def __init__(self, has_users: bool):
            self.has_users = has_users

        def begin(self):
            return FakeConn(self.has_users)

    class FakeInspector:
        def __init__(self, has_users: bool):
            self._has_users = has_users

        def has_table(self, name: str) -> bool:
            return self._has_users and name == "users"

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost:5432/db")
    monkeypatch.setattr(migrate.Base.metadata, "create_all", lambda conn: executed.append("CREATE_ALL"))

    # Fresh DB (has_users=False) skips 001 and applies 002..008
    executed.clear()
    monkeypatch.setattr(migrate, "get_engine", lambda url: FakeEngine(False))
    monkeypatch.setattr(migrate, "inspect", lambda conn: FakeInspector(False))
    migrate.main()
    assert not any("ADD COLUMN IF NOT EXISTS is_admin" in s for s in executed)
    assert any("INSERT INTO plans" in s for s in executed)
    assert any("CREATE TABLE IF NOT EXISTS api_keys" in s for s in executed)

    # Existing legacy DB (has_users=True) runs 001..008
    executed.clear()
    monkeypatch.setattr(migrate, "get_engine", lambda url: FakeEngine(True))
    monkeypatch.setattr(migrate, "inspect", lambda conn: FakeInspector(True))
    migrate.main()
    assert any("ADD COLUMN IF NOT EXISTS is_admin" in s for s in executed)
    assert any("uq_dns_records_domain_kind_value" in s for s in executed)
