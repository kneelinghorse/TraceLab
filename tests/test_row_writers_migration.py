"""The migration that adds the writer record keeps every row and points at no key."""

import importlib.util
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from alembic.migration import MigrationContext
from alembic.operations import Operations

WRITTEN_TABLES = ("missions", "ledger_entries", "reports", "documents")
WRITER_COLUMNS = {"writer_kind", "writer_key_id", "writer_key_name", "writer_client"}


def _migration():
    source = Path(__file__).resolve().parents[1] / "alembic/versions/060_row_writers.py"
    spec = importlib.util.spec_from_file_location("row_writers_migration", source)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def _columns(conn, table) -> dict[str, dict]:
    return {column["name"]: column for column in inspect(conn).get_columns(table)}


def test_it_follows_the_report_origin_migration():
    migration = _migration()
    assert migration.revision == "060_row_writers"
    assert migration.down_revision == "059_report_origin"


def test_it_adds_the_record_to_the_four_tables_and_keeps_their_rows(monkeypatch):
    migration = _migration()
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE api_keys (id CHAR(36) PRIMARY KEY, name VARCHAR(255) NOT NULL)"))
        conn.execute(text("INSERT INTO api_keys VALUES ('key', 'An old key')"))
        for table in WRITTEN_TABLES:
            conn.execute(text(f"CREATE TABLE {table} (id CHAR(36) PRIMARY KEY, title TEXT NOT NULL)"))
            conn.execute(text(f"INSERT INTO {table} VALUES ('row', 'written before the record existed')"))  # noqa: S608 - a table name from the tuple above
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(conn)))

        migration.upgrade()

        for table in WRITTEN_TABLES:
            columns = _columns(conn, table)
            assert set(columns) >= WRITER_COLUMNS, table
            assert all(columns[name]["nullable"] for name in WRITER_COLUMNS), table
            # Keys are deleted outright when they are revoked, so nothing may point at them.
            assert inspect(conn).get_foreign_keys(table) == [], table
            row = conn.execute(
                text(f"SELECT title, writer_kind, writer_key_id, writer_key_name, writer_client FROM {table}")  # noqa: S608 - a table name from the tuple above
            ).one()
            assert tuple(row) == ("written before the record existed", None, None, None, None)
        assert _columns(conn, "api_keys")["last_client"]["nullable"]
        assert tuple(conn.execute(text("SELECT name, last_client FROM api_keys")).one()) == ("An old key", None)

        migration.downgrade()

        for table in WRITTEN_TABLES:
            assert not WRITER_COLUMNS & set(_columns(conn, table)), table
            kept = conn.execute(text(f"SELECT title FROM {table}")).scalar()  # noqa: S608 - a table name from the tuple above
            assert kept == "written before the record existed"
        assert "last_client" not in _columns(conn, "api_keys")
        assert conn.execute(text("SELECT name FROM api_keys")).scalar() == "An old key"


def test_upgrade_and_downgrade_first_take_every_table_the_migration_touches(monkeypatch):
    """Both directions, all five tables, before the first change, with the waiting rules left at their defaults."""
    migration = _migration()
    engine = create_engine("sqlite://")
    calls = []
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE api_keys (id CHAR(36) PRIMARY KEY)"))
        for table in WRITTEN_TABLES:
            conn.execute(text(f"CREATE TABLE {table} (id CHAR(36) PRIMARY KEY)"))
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(conn)))

        def taken(bind, tables, **options):
            calls.append(
                {
                    "tables": sorted(tables),
                    "options": options,
                    "on the migration's connection": bind is migration.op.get_bind(),
                    "changed so far": sorted(
                        table
                        for table in (*WRITTEN_TABLES, "api_keys")
                        if {"writer_kind", "last_client"} & set(_columns(conn, table))
                    ),
                }
            )

        monkeypatch.setattr(migration, "lock_tables_together", taken)
        migration.upgrade()
        migration.downgrade()

    every_table = sorted((*WRITTEN_TABLES, "api_keys"))
    assert calls == [
        {"tables": every_table, "options": {}, "on the migration's connection": True, "changed so far": []},
        {"tables": every_table, "options": {}, "on the migration's connection": True, "changed so far": every_table},
    ]


def test_its_columns_are_the_models_columns():
    """The migration and the models are written by hand in two places; this keeps them the same."""
    from app.core.database import Base
    from app.models import api_key, document, evidence_ledger, mission, report  # noqa: F401

    migration = _migration()
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE api_keys (id CHAR(36) PRIMARY KEY)"))
        for table in WRITTEN_TABLES:
            conn.execute(text(f"CREATE TABLE {table} (id CHAR(36) PRIMARY KEY)"))
        original = migration.op
        migration.op = Operations(MigrationContext.configure(conn))
        try:
            migration.upgrade()
        finally:
            migration.op = original
        for table in (*WRITTEN_TABLES, "api_keys"):
            names = WRITER_COLUMNS if table != "api_keys" else {"last_client"}
            migrated = _columns(conn, table)
            for name in names:
                model_type = Base.metadata.tables[table].c[name].type
                assert str(migrated[name]["type"]) == str(model_type.compile(dialect=conn.dialect)), (table, name)


def test_the_migrations_table_locks_are_left_to_postgresql():
    """SQLite has no table locks to take; the tables need not even exist."""
    from sqlalchemy import event

    from app.core.migration_locks import lock_tables_together

    engine = create_engine("sqlite://")
    statements = []
    event.listen(engine, "before_cursor_execute", lambda *args: statements.append(args[2]))
    with engine.connect() as conn:
        lock_tables_together(conn, ("no_such_table",))
    assert statements == []
