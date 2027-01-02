"""A migration's table locks, taken all at once or not at all, on a real PostgreSQL.

`ALTER TABLE` queues for its lock, and every other query on the table then queues behind
it. A migration over several tables also waits for a later table while it already holds the
earlier ones. `lock_tables_together` asks for every lock in one statement that fails at
once when any is taken, holds nothing while it waits, and tries again for a bounded time.
"""

from __future__ import annotations

import threading
import time
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from alembic import command
from app.core.migration_locks import lock_tables_together

pytestmark = pytest.mark.integration

REV_059 = "059_report_origin"


@pytest.fixture
def two_tables(pg_engine):
    names = (f"lock_first_{uuid4().hex[:8]}", f"lock_second_{uuid4().hex[:8]}")
    with pg_engine.begin() as conn:
        for name in names:
            conn.execute(text(f'CREATE TABLE "{name}" (id integer)'))
    yield names
    with pg_engine.begin() as conn:
        for name in names:
            conn.execute(text(f'DROP TABLE IF EXISTS "{name}"'))


def _held(conn, table: str) -> set[str]:
    """The lock modes this session holds on a table."""
    rows = conn.execute(
        text(
            "SELECT l.mode FROM pg_locks l JOIN pg_class c ON c.oid = l.relation "
            "WHERE c.relname = :table AND l.pid = pg_backend_pid() AND l.granted"
        ),
        {"table": table},
    )
    return {row[0] for row in rows}


def _readable_at_once(engine, table: str) -> float:
    """Read the table as an ordinary query would, giving up after 300 ms. Returns the seconds it took."""
    started = time.monotonic()
    with engine.connect() as conn:
        conn.execute(text("SET lock_timeout = '300ms'"))
        conn.execute(text(f'SELECT count(*) FROM "{table}"')).scalar()  # noqa: S608 - the test's own table name
    return time.monotonic() - started


class TestLockTablesTogether:
    def test_free_tables_are_all_locked(self, pg_engine, two_tables):
        with pg_engine.connect() as conn, conn.begin() as transaction:
            lock_tables_together(conn, two_tables)
            for table in two_tables:
                assert _held(conn, table) == {"AccessExclusiveLock"}
            transaction.rollback()

    def test_while_one_table_is_in_use_none_is_held(self, pg_engine, two_tables):
        first, second = two_tables
        outcome: dict[str, object] = {}

        def migrate():
            with pg_engine.connect() as conn, conn.begin() as transaction:
                started = time.monotonic()
                try:
                    lock_tables_together(conn, two_tables, budget_seconds=1.0, pause_seconds=0.05)
                    outcome["result"] = "locked"
                except OperationalError as error:
                    outcome["result"] = getattr(error.orig, "pgcode", None)
                outcome["seconds"] = time.monotonic() - started
                outcome["held_afterwards"] = _held(conn, first) | _held(conn, second)
                # The transaction is still usable: the failed attempts were undone one by one.
                outcome["still_usable"] = conn.execute(text("SELECT 1")).scalar()
                transaction.rollback()

        with pg_engine.connect() as reader, reader.begin() as reading:
            # An ordinary transaction that has read the SECOND table and not finished.
            reader.execute(text(f'SELECT count(*) FROM "{second}"')).scalar()  # noqa: S608 - the test's own table name
            worker = threading.Thread(target=migrate)
            worker.start()
            waits = []
            while worker.is_alive():
                # The FIRST table stays readable all the while: nothing is held on it.
                waits.append(_readable_at_once(pg_engine, first))
                time.sleep(0.05)
            worker.join()
            reading.rollback()

        assert outcome["result"] == "55P03", outcome  # lock_not_available, after the budget
        assert outcome["seconds"] >= 1.0
        assert outcome["held_afterwards"] == set()
        assert outcome["still_usable"] == 1
        assert len(waits) >= 3 and max(waits) < 0.25, waits

    def test_the_locks_are_taken_as_soon_as_the_other_session_lets_go(self, pg_engine, two_tables):
        first, second = two_tables
        outcome: dict[str, object] = {}

        def migrate():
            with pg_engine.connect() as conn, conn.begin() as transaction:
                started = time.monotonic()
                lock_tables_together(conn, two_tables, budget_seconds=20.0, pause_seconds=0.05)
                outcome["seconds"] = time.monotonic() - started
                outcome["held"] = {table: _held(conn, table) for table in two_tables}
                transaction.rollback()

        with pg_engine.connect() as reader:
            reading = reader.begin()
            reader.execute(text(f'SELECT count(*) FROM "{second}"')).scalar()  # noqa: S608 - the test's own table name
            worker = threading.Thread(target=migrate)
            worker.start()
            time.sleep(0.6)
            reading.rollback()
            worker.join(timeout=15)

        assert not worker.is_alive()
        assert 0.5 <= outcome["seconds"] < 5.0, outcome
        assert outcome["held"] == {first: {"AccessExclusiveLock"}, second: {"AccessExclusiveLock"}}

    def test_any_other_error_is_raised_at_once(self, pg_engine):
        with pg_engine.connect() as conn, conn.begin() as transaction:
            started = time.monotonic()
            with pytest.raises(ProgrammingError):
                lock_tables_together(conn, ("no_such_table_for_this_test",), budget_seconds=10.0)
            assert time.monotonic() - started < 2.0
            transaction.rollback()

    def test_a_table_name_is_quoted(self, pg_engine):
        name = f"Lock Odd {uuid4().hex[:6]}"
        with pg_engine.begin() as conn:
            conn.execute(text(f'CREATE TABLE "{name}" (id integer)'))
        try:
            with pg_engine.connect() as conn, conn.begin() as transaction:
                lock_tables_together(conn, (name,))
                assert _held(conn, name) == {"AccessExclusiveLock"}
                transaction.rollback()
        finally:
            with pg_engine.begin() as conn:
                conn.execute(text(f'DROP TABLE IF EXISTS "{name}"'))


class TestTheRowWritersMigrationUsesIt:
    def test_it_waits_for_the_last_table_without_holding_the_first(self, alembic_cfg, migration_db_url):
        """api_keys is the last table migration 060 touches and missions the first."""
        engine = create_engine(migration_db_url)
        result: dict[str, object] = {}

        def upgrade():
            try:
                command.upgrade(alembic_cfg, "head")
                result["upgraded"] = True
            except Exception as error:  # noqa: BLE001 - reported to the test below
                result["error"] = repr(error)

        try:
            command.upgrade(alembic_cfg, REV_059)
            with engine.connect() as reader:
                reading = reader.begin()
                reader.execute(text("SELECT count(*) FROM api_keys")).scalar()
                worker = threading.Thread(target=upgrade)
                worker.start()
                waits = []
                deadline = time.monotonic() + 1.5
                while time.monotonic() < deadline:
                    waits.append(_readable_at_once(engine, "missions"))
                    time.sleep(0.1)
                still_waiting = worker.is_alive()
                reading.rollback()
                worker.join(timeout=30)

            assert still_waiting, "the migration did not wait for the table that was in use"
            assert result == {"upgraded": True}, result
            assert max(waits) < 0.25, waits
            assert "writer_kind" in {column["name"] for column in inspect(engine).get_columns("missions")}
            assert "last_client" in {column["name"] for column in inspect(engine).get_columns("api_keys")}
        finally:
            engine.dispose()
