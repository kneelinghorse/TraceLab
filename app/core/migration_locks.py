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
from sqlalchemy.exc import OperationalError

# PostgreSQL's code for "could not obtain lock", which is what NOWAIT raises.
LOCK_NOT_AVAILABLE = "55P03"


def lock_tables_together(
    bind: Connection,
    tables: Sequence[str],
    *,
    budget_seconds: float = 30.0,
    pause_seconds: float = 0.2,
) -> None:
    """On PostgreSQL, take the strongest lock on every table at once, or on none of them.

    One statement asks for all the locks and fails at once if any is taken. Each attempt
    runs inside a savepoint, so a failed one gives back whatever it had got and the
    migration waits holding nothing. It tries again every ``pause_seconds`` until
    ``budget_seconds`` have passed, then raises, and the migration fails having changed
    nothing. Call it inside the migration's transaction, before the first change.

    It never queues, so other queries are never made to wait behind it; steady use of the
    tables with no gap at all would use up the budget. Other databases need none of this
    and are left alone.
    """
    if bind.dialect.name != "postgresql":
        return
    quote = bind.dialect.identifier_preparer.quote
    statement = text(f"LOCK TABLE {', '.join(quote(table) for table in tables)} IN ACCESS EXCLUSIVE MODE NOWAIT")
    deadline = time.monotonic() + budget_seconds
    while True:
        try:
            with bind.begin_nested():
                bind.execute(statement)
            return
        except OperationalError as error:
            if getattr(error.orig, "pgcode", None) != LOCK_NOT_AVAILABLE or time.monotonic() >= deadline:
                raise
        time.sleep(pause_seconds)
