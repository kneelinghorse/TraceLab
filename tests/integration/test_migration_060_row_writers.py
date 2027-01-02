"""Up/down test for migration 060_row_writers against a real PostgreSQL.

SQLite does not enforce foreign keys, so the promise that a row outlives the key that
wrote it is proved here, on the schema the migrations alone produce.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from alembic import command

pytestmark = pytest.mark.integration

REV_059 = "059_report_origin"
_HASH = "placeholder-not-a-real-hash"
WRITTEN_TABLES = ("missions", "ledger_entries", "reports", "documents")
WRITER_COLUMNS = {
    "writer_kind": "VARCHAR(16)",
    "writer_key_id": "UUID",
    "writer_key_name": "VARCHAR(255)",
    "writer_client": "VARCHAR(200)",
}


def _columns(engine, table) -> dict[str, dict]:
    return {column["name"]: column for column in inspect(engine).get_columns(table)}


class TestRowWritersMigration:
    def test_upgrade_adds_the_record_and_downgrade_removes_it(self, alembic_cfg, migration_db_url):
        engine = create_engine(migration_db_url)
        try:
            command.upgrade(alembic_cfg, "head")
            for table in WRITTEN_TABLES:
                columns = _columns(engine, table)
                for name, kind in WRITER_COLUMNS.items():
                    assert name in columns, f"{table} has no {name}"
                    assert columns[name]["nullable"] is True
                    assert str(columns[name]["type"]) == kind
                referred = {key["referred_table"] for key in inspect(engine).get_foreign_keys(table)}
                assert "api_keys" not in referred, f"{table} must not point at the key table"
            last_client = _columns(engine, "api_keys")["last_client"]
            assert last_client["nullable"] is True and str(last_client["type"]) == "VARCHAR(200)"

            command.downgrade(alembic_cfg, REV_059)
            for table in WRITTEN_TABLES:
                assert not set(WRITER_COLUMNS) & set(_columns(engine, table)), table
            assert "last_client" not in _columns(engine, "api_keys")
        finally:
            engine.dispose()

    def test_the_migrated_tables_hold_every_column_the_models_declare(self, alembic_cfg, migration_db_url):
        from app.core.database import Base
        from app.models import api_key, document, evidence_ledger, mission, report  # noqa: F401

        engine = create_engine(migration_db_url)
        try:
            command.upgrade(alembic_cfg, "head")
            for table in (*WRITTEN_TABLES, "api_keys"):
                declared = set(Base.metadata.tables[table].c.keys())
                missing = declared - set(_columns(engine, table))
                assert not missing, f"{table}: the models declare {sorted(missing)} and no migration adds them"
        finally:
            engine.dispose()

    def test_a_row_outlives_the_key_that_wrote_it(self, alembic_cfg, migration_db_url):
        from app.models.api_key import APIKey
        from app.models.mission import Mission
        from app.models.project import Project
        from app.models.user import User

        engine = create_engine(migration_db_url)
        try:
            command.upgrade(alembic_cfg, "head")
            with sessionmaker(bind=engine)() as db:
                user = User(email=f"{uuid4().hex}@example.test", display_name="Key owner", password_hash=_HASH, role="member")
                db.add(user)
                db.flush()
                key = APIKey(user_id=user.id, name="Research agent", key_hash=_HASH, key_prefix="tl_00000000")
                project = Project(name="Row writers", owner_id=user.id)
                db.add_all([key, project])
                db.flush()
                mission = Mission(
                    project_id=project.id, mission_id=f"WHO-{uuid4().hex[:8]}", title="Written with a key",
                    objective="Outlive the key.", success_criteria=["The record stays"],
                    writer_kind="key", writer_key_id=key.id, writer_key_name=key.name,
                    writer_client="tracelab-mcp/2.2.2 (darwin)",
                )
                db.add(mission)
                db.commit()
                key_id, mission_id = key.id, mission.id

                db.delete(key)
                db.commit()

                assert db.execute(text("SELECT count(*) FROM api_keys WHERE id = :id"), {"id": key_id}).scalar() == 0
                kept = db.get(Mission, mission_id)
                assert (kept.writer_kind, kept.writer_key_id, kept.writer_key_name, kept.writer_client) == (
                    "key", key_id, "Research agent", "tracelab-mcp/2.2.2 (darwin)",
                )
        finally:
            engine.dispose()
