"""How lock_tables_together waits: checked against a stand-in connection and a clock that is not real.

What it does to real tables is checked on PostgreSQL in tests/integration/test_migration_locks.py.
"""

import inspect

import pytest
from sqlalchemy import create_mock_engine
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

from app.core import migration_locks
from app.core.migration_locks import lock_tables_together

LOCK = "LOCK TABLE first, second IN ACCESS EXCLUSIVE MODE NOWAIT"


class _DriverError(Exception):
    def __init__(self, pgcode):
        super().__init__(pgcode)
        self.pgcode = pgcode


def _refused(pgcode="55P03"):
    return OperationalError(LOCK, {}, _DriverError(pgcode))


class _Clock:
    """Time that moves only when the code under test sleeps."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class _Connection:
    """Records every statement. Each attempt at the lock takes the next outcome; the last one repeats."""

    dialect = postgresql.dialect()

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.statements = []
        self.attempts = 0

    def _record(self, statement):
        self.statements.append(" ".join(str(statement).split()))

    def exec_driver_sql(self, statement):
        self._record(statement)

    def execute(self, statement, parameters=None):
        self._record(statement)
        if "LOCK TABLE" not in str(statement):
            return []
        self.attempts += 1
        assert self.attempts <= 500, "it never gave up"
        outcome = self.outcomes[min(self.attempts, len(self.outcomes)) - 1]
        if outcome is not None:
            raise outcome
        return None


@pytest.fixture
def clock(monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(migration_locks, "time", clock)
    return clock


def test_it_tries_again_every_pause_until_the_budget_is_spent(clock):
    conn = _Connection(_refused())

    with pytest.raises(OperationalError) as raised:
        lock_tables_together(conn, ("first", "second"), budget_seconds=1.0, pause_seconds=0.25)

    assert raised.value.orig.pgcode == "55P03"
    # At 0, 0.25, 0.5, 0.75 and 1.0 seconds: the attempt that finds the budget spent is the last.
    assert conn.attempts == 5
    assert clock.sleeps == [0.25, 0.25, 0.25, 0.25]
    assert "Could not lock first, second within 1 seconds." in str(raised.value)


def test_it_stops_waiting_as_soon_as_the_tables_are_free(clock):
    conn = _Connection(_refused(), _refused(), None)

    lock_tables_together(conn, ("first", "second"), budget_seconds=60.0, pause_seconds=0.5)

    assert conn.attempts == 3
    assert clock.sleeps == [0.5, 0.5]


def test_by_default_it_waits_thirty_seconds_and_asks_five_times_a_second():
    parameters = inspect.signature(lock_tables_together).parameters
    assert parameters["budget_seconds"].default == 30.0
    assert parameters["pause_seconds"].default == 0.2


def test_the_default_budget_is_honoured(clock):
    conn = _Connection(_refused())

    with pytest.raises(OperationalError):
        lock_tables_together(conn, ("first", "second"))

    assert 29.9 <= sum(clock.sleeps) <= 30.2
    assert set(clock.sleeps) == {0.2}


@pytest.mark.parametrize("pgcode", ["57014", "57P01", "40P01", None], ids=["cancelled", "shut down", "deadlock", "no code"])
def test_only_a_lock_somebody_holds_is_waited_for(clock, pgcode):
    """Any other failure is raised at once: waiting would not cure it."""
    conn = _Connection(_refused(pgcode))

    with pytest.raises(OperationalError):
        lock_tables_together(conn, ("first", "second"), budget_seconds=60.0)

    assert conn.attempts == 1
    assert clock.sleeps == []


def test_every_attempt_gives_its_savepoint_back(clock):
    """A savepoint that is only rolled back to stays open; 150 of them would be left in one transaction."""
    conn = _Connection(_refused(), None)

    lock_tables_together(conn, ("first", "second"))

    taken = [statement for statement in conn.statements if statement.startswith(("SAVEPOINT", "ROLLBACK", "RELEASE", "LOCK"))]
    assert taken == [
        "SAVEPOINT lock_tables_together",
        LOCK,
        "ROLLBACK TO SAVEPOINT lock_tables_together",
        "RELEASE SAVEPOINT lock_tables_together",
        "SAVEPOINT lock_tables_together",
        LOCK,
        "RELEASE SAVEPOINT lock_tables_together",
    ]


def test_a_script_written_with_sql_mode_takes_the_locks_once():
    """`alembic upgrade --sql` has no connection to try again on: the statement goes into the script."""
    written = []
    offline = create_mock_engine("postgresql+psycopg2://", lambda statement, *args, **kwargs: written.append(str(statement)))

    lock_tables_together(offline, ("first", "second"))

    assert written == [LOCK]
