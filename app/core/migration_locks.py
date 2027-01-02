"""Take the table locks a migration needs without holding the tables up while it waits.

``ALTER TABLE`` queues for its lock, and every other query on the table then queues
behind it. A migration over several tables also waits for a later table while it already
holds the earlier ones, so one slow reader of the last table stalls every table before
it, and a transaction that reads the tables in another order can be made the victim of a
deadlock.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.engine.mock import MockConnection
from sqlalchemy.exc import OperationalError

# PostgreSQL's code for "could not obtain lock", which is what NOWAIT raises.
LOCK_NOT_AVAILABLE = "55P03"

_SAVEPOINT = "lock_tables_together"

_HOLDERS = text(
    """
    SELECT l.pid, c.relname AS table_name, l.mode, a.backend_type, a.state, a.application_name,
           round(extract(epoch FROM now() - a.xact_start)) AS open_seconds
    FROM pg_locks l
    JOIN pg_class c ON c.oid = l.relation
    LEFT JOIN pg_stat_activity a ON a.pid = l.pid
    WHERE l.granted AND l.pid <> pg_backend_pid() AND c.relname = ANY(:tables)
    ORDER BY a.xact_start NULLS LAST, l.pid, c.relname
    """
)


def lock_tables_together(
    bind: Connection,
    tables: Sequence[str],
    *,
    budget_seconds: float = 30.0,
    pause_seconds: float = 0.2,
) -> None:
    """On PostgreSQL, take the strongest lock on every table at once, or on none of them.

    One statement asks for all the locks and fails at once if any is taken. Each attempt
    runs inside a savepoint that is undone and given back, so a failed one keeps nothing
    and the migration waits holding nothing. It tries again every ``pause_seconds`` until
    ``budget_seconds`` have passed, then raises PostgreSQL's error with the sessions that
    hold the tables added to it, and the migration fails having changed nothing. Call it inside the migration's transaction,
    before the first change. Other databases need none of this and are left alone.

    What it does not do:

    - It never queues, so nobody is made to wait behind it, and so it has no place in a
      line. It needs a moment when all the tables are free at once. Steady use with no
      such moment uses up the budget, and so does anything that holds one of them for the
      whole of it: a transaction left open, which can be one that only wrote to a table
      with a foreign key to these, or a vacuum, which a waiting lock would have cancelled
      and this does not.
    - It gives up only its own attempts. Alembic runs every pending migration in one
      transaction here, so a second migration that calls this in the same run waits while
      the first one's tables are still locked. Deploy two such migrations one at a time.
    - Tables are named plainly, in the default schema.

    With ``alembic upgrade --sql`` there is no connection to try again on; the statement
    is written into the script once, for whoever runs the script.
    """
    if bind.dialect.name != "postgresql":
        return
    quote = bind.dialect.identifier_preparer.quote
    statement = text(f"LOCK TABLE {', '.join(quote(table) for table in tables)} IN ACCESS EXCLUSIVE MODE NOWAIT")
    if isinstance(bind, MockConnection):
        bind.execute(statement)
        return
    deadline = time.monotonic() + budget_seconds
    while True:
        bind.exec_driver_sql(f"SAVEPOINT {_SAVEPOINT}")
        try:
            bind.execute(statement)
        except OperationalError as error:
            if getattr(error.orig, "pgcode", None) != LOCK_NOT_AVAILABLE:
                # Not a lock somebody holds: waiting would not cure it.
                raise
            # Undo the attempt and give the savepoint back. Rolled back to and not
            # released it would stay open, one more for every attempt.
            bind.exec_driver_sql(f"ROLLBACK TO SAVEPOINT {_SAVEPOINT}")
            bind.exec_driver_sql(f"RELEASE SAVEPOINT {_SAVEPOINT}")
            if time.monotonic() >= deadline:
                error.add_detail(_who_holds(bind, tables, budget_seconds))
                raise
        else:
            bind.exec_driver_sql(f"RELEASE SAVEPOINT {_SAVEPOINT}")
            return
        time.sleep(pause_seconds)


def _who_holds(bind: Connection, tables: Sequence[str], budget_seconds: float) -> str:
    """The sessions that hold the tables, for the error a failed deploy shows. No query text is read.

    It goes into the error and not into a log: Alembic's logging setup switches off loggers
    that already exist when it runs, so a log line from here could be lost without a sign.
    """
    gave_up = f"Could not lock {', '.join(tables)} within {budget_seconds:g} seconds."
    try:
        holders = [
            f"pid {row.pid} ({row.backend_type or 'unknown'}, {row.state or 'no state'}, "
            f"transaction open {row.open_seconds if row.open_seconds is not None else '?'} s, "
            f"application {row.application_name or 'unnamed'!r}) holds {row.mode} on {row.table_name}"
            for row in bind.execute(_HOLDERS, {"tables": list(tables)})
        ]
    except Exception:  # noqa: BLE001 - the lock error is what the caller must see, not this report's
        return f"{gave_up} Who holds them could not be read."
    if holders:
        return f"{gave_up} Held now: {'; '.join(holders)}."
    return f"{gave_up} Nothing holds them at this moment: they were in use at every attempt."
