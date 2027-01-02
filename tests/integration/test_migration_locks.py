"""A migration's table locks, taken all at once or not at all, on a real PostgreSQL.

`ALTER TABLE` queues for its lock, and every other query on the table then queues behind
it. A migration over several tables also waits for a later table while it already holds the
earlier ones. `lock_tables_together` asks for every lock in one statement that fails at
once when any is taken, holds nothing while it waits, and tries again for a bounded time.
"""

from __future__ import annotations

import io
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


def _read_without_queueing(engine, table: str) -> None:
    """Read the table as an ordinary query would. Fails if the read has to wait 300 ms for a lock.

    PostgreSQL counts only the time spent waiting for the lock, so a slow machine does
    not fail this; a table somebody holds does.
    """
    with engine.connect() as conn:
        conn.execute(text("SET lock_timeout = '300ms'"))
        conn.execute(text(f'SELECT count(*) FROM "{table}"')).scalar()  # noqa: S608 - the test's own table name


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
            worker = threading.Thread(target=migrate, daemon=True)
            worker.start()
            reads = 0
            patience = time.monotonic() + 30
            while worker.is_alive():
                assert time.monotonic() < patience, "it never gave up, with a budget of one second"
                # The FIRST table stays readable all the while: nothing is held on it.
                _read_without_queueing(pg_engine, first)
                reads += 1
                time.sleep(0.05)
            worker.join()
            reading.rollback()

        assert outcome["result"] == "55P03", outcome  # lock_not_available, after the budget
        assert outcome["seconds"] >= 1.0
        assert outcome["held_afterwards"] == set()
        assert outcome["still_usable"] == 1
        assert reads >= 3

    def test_the_locks_are_taken_as_soon_as_the_other_session_lets_go(self, pg_engine, two_tables):
        first, second = two_tables
        outcome: dict[str, object] = {}
        trying, let_go = threading.Event(), threading.Event()

        def migrate():
            with pg_engine.connect() as conn, conn.begin() as transaction:
                started = time.monotonic()
                trying.set()
                lock_tables_together(conn, two_tables, budget_seconds=60.0, pause_seconds=0.05)
                outcome["seconds"] = time.monotonic() - started
                outcome["after_the_other_let_go"] = let_go.is_set()
                outcome["held"] = {table: _held(conn, table) for table in two_tables}
                transaction.rollback()

        with pg_engine.connect() as reader:
            reading = reader.begin()
            reader.execute(text(f'SELECT count(*) FROM "{second}"')).scalar()  # noqa: S608 - the test's own table name
            worker = threading.Thread(target=migrate, daemon=True)
            worker.start()
            assert trying.wait(timeout=30)
            time.sleep(0.6)
            let_go.set()
            reading.rollback()
            worker.join(timeout=30)

        assert not worker.is_alive()
        # It waited for the whole of the other session's 0.6 seconds, and not much longer.
        assert outcome["after_the_other_let_go"] is True
        assert 0.6 <= outcome["seconds"] < 10.0, outcome
        assert outcome["held"] == {first: {"AccessExclusiveLock"}, second: {"AccessExclusiveLock"}}

    def test_failed_attempts_leave_nothing_open(self, pg_engine, two_tables):
        """Each attempt is a subtransaction. One that is rolled back to and not released stays open."""
        _, second = two_tables
        with pg_engine.connect() as reader, reader.begin() as reading:
            reader.execute(text(f'SELECT count(*) FROM "{second}"')).scalar()  # noqa: S608 - the test's own table name
            with pg_engine.connect() as conn, conn.begin() as transaction:
                with pytest.raises(OperationalError):
                    lock_tables_together(conn, two_tables, budget_seconds=1.0, pause_seconds=0.02)
                left_open = conn.execute(
                    text("SELECT count(*) FROM pg_locks WHERE pid = pg_backend_pid() AND locktype = 'transactionid'")
                ).scalar()
                transaction.rollback()
            reading.rollback()

        # Dozens of attempts were made in that second; at most the transaction's own id is left.
        assert left_open <= 1

    def test_giving_up_names_who_holds_the_tables(self, pg_engine, two_tables):
        """The error a failed deploy prints says what to look at; it does not depend on any logging setup."""
        first, second = two_tables
        with pg_engine.connect() as reader, reader.begin() as reading:
            reader.execute(text(f'SELECT count(*) FROM "{second}"')).scalar()  # noqa: S608 - the test's own table name
            holder = reader.execute(text("SELECT pg_backend_pid()")).scalar()
            with pg_engine.connect() as conn, conn.begin() as transaction:
                with pytest.raises(OperationalError) as raised:
                    lock_tables_together(conn, two_tables, budget_seconds=0.3, pause_seconds=0.05)
                still_usable = conn.execute(text("SELECT 1")).scalar()
                transaction.rollback()
            reading.rollback()

        said = str(raised.value)
        assert raised.value.orig.pgcode == "55P03"
        assert f"Could not lock {first}, {second} within 0.3 seconds." in said
        held = said.split("Held now:")[1].split("\n")[0]
        assert f"pid {holder} (client backend, idle in transaction" in held
        assert f"holds AccessShareLock on {second}" in held
        assert first not in held
        assert still_usable == 1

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
    LOCK = "LOCK TABLE missions, ledger_entries, reports, documents, api_keys IN ACCESS EXCLUSIVE MODE NOWAIT"

    @pytest.mark.parametrize("direction", ["upgrade", "downgrade"])
    def test_written_as_a_script_it_takes_the_locks_before_the_first_change(self, alembic_cfg, direction):
        """`alembic upgrade --sql` writes SQL for someone to run by hand; there is no connection to try again on."""
        alembic_cfg.output_buffer = io.StringIO()

        if direction == "upgrade":
            command.upgrade(alembic_cfg, f"{REV_059}:060_row_writers", sql=True)
        else:
            command.downgrade(alembic_cfg, f"060_row_writers:{REV_059}", sql=True)

        script = alembic_cfg.output_buffer.getvalue()
        assert script.count(self.LOCK) == 1
        assert script.index(self.LOCK) < script.index("ALTER TABLE")
        assert "SAVEPOINT" not in script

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
                worker = threading.Thread(target=upgrade, daemon=True)
                worker.start()
                reads = 0
                deadline = time.monotonic() + 1.5
                while time.monotonic() < deadline:
                    _read_without_queueing(engine, "missions")
                    reads += 1
                    time.sleep(0.1)
                still_waiting = worker.is_alive()
                reading.rollback()
                worker.join(timeout=60)

            assert not worker.is_alive(), "the migration did not finish once the table was free"
            assert still_waiting, "the migration did not wait for the table that was in use"
            assert result == {"upgraded": True}, result
            assert reads >= 3
            assert "writer_kind" in {column["name"] for column in inspect(engine).get_columns("missions")}
            assert "last_client" in {column["name"] for column in inspect(engine).get_columns("api_keys")}
        finally:
            engine.dispose()
