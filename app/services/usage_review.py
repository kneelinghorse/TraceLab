"""The usage review: what agents did, week by week, read from the counted calls (S69-READS).

Three groups of calls are kept apart. The service account's are the DeepSearch worker's.
A benchmark's are those sent with the benchmark label. Everything else that was counted is
an agent's.

Two figures say whether agents look at what is already known before they start new
research. A research start is a mission an agent submitted, or an evidence session an
agent began. A recall call is a ledger search, a document search or an ask.

- Recall before research: the share of research starts whose caller made a successful
  recall call on the same project in the sixty minutes before.
- Ledger recall per research start: successful ledger searches that returned at least
  one entry, divided by research starts. A search read on through its pages is one search.

Everything in a figure is read from the count. A session began when the earliest entry
under a project's session key was written, which only the ledger knows; but it is a start
only when the count holds the capture call that wrote that entry, and it is dated at that
call's arrival, as a submitted mission is. So a call the count does not hold, because it
was made before counting began or because its row could not be written, is missing from
both sides of each figure and cannot make one read lower than it was.

The names callers send and the number of calls they make are theirs to choose. Grouping
is done by the database, and the calls a figure is worked out from are read one at a time,
so what the review holds in memory does not grow with either.

Read side only. Nothing here limits, blocks or bills.
"""

from __future__ import annotations

import bisect
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, case, distinct, func, or_, select
from sqlalchemy.orm import Session

from app.core.access_events import BENCHMARK, KEEP_DAYS, KINDS, OTHER, PACKAGE_CLIENT
from app.core.attribution import KEY, SIGNED_IN
from app.core.config import settings
from app.core.security import ROLE_SERVICE
from app.models.access_event import AccessEvent
from app.models.evidence_ledger import LedgerEntry
from app.models.usage_record import UsageRecord
from app.schemas.usage_review import (
    CallGroup,
    ClientCalls,
    LedgerRecallPerResearchStart,
    MissionWaits,
    OtherClients,
    RecallBeforeResearch,
    ResearchStarts,
    TableRow,
    TokensOfKind,
    UsageReviewResponse,
    UsageWeek,
)
from app.services.evidence_ledger import MCP_AGENT_ORIGIN

DEFAULT_WEEKS = 4
MAX_WEEKS = 26

# Nothing was counted before 2027. A first day earlier than this can only be a mistake.
EARLIEST_START = date(2020, 1, 1)

# A caller chooses the name it sends. This many clients are named; the rest are added up.
CLIENTS_NAMED = 10

# The rows of the plan's "One week of calls" table, in its order. A ledger search is in
# two of them, as it was there.
TABLE_ROWS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("waiting", "Agents waiting", ("mission_status",)),
    (
        "writing",
        "Agents writing",
        ("evidence_capture", "session_note", "mission_create", "mission_create_submit", "document_upload",
         "session_promote"),
    ),
    (
        "reading_documents_and_reports",
        "Agents reading documents and reports",
        ("document_chunks", "document_content", "document", "report"),
    ),
    ("reading_the_ledger", "Agents reading the ledger", ("ledger_list", "ledger_search", "ledger_entry")),
    ("searching_and_asking", "Agents searching and asking", ("document_search", "ask", "ledger_search")),
    ("everything_else", "Agents, everything else", ("mission_submit", OTHER)),
    (
        "little_used",
        "The pre-flight check, saved searches, relationship graph, Librarian",
        ("preflight", "saved_search", "relationship_graph", "librarian"),
    ),
)

SUBMIT_KINDS = ("mission_submit", "mission_create_submit")
CAPTURE_KIND = "evidence_capture"
RECALL_KINDS = ("ledger_search", "document_search", "ask")
RECALL_WINDOW = timedelta(minutes=60)

# An entry is written before its call's answer ends, and both times are read from one
# clock. This much is allowed for the time taken being kept in whole milliseconds, and for
# the clock being set while the call was under way.
CLOCK_SLACK = timedelta(seconds=1)

# Calls a figure is worked out from are read from the database this many at a time.
_READ_AT_A_TIME = 1000

_AGENT, _SERVICE_ACCOUNT, _BENCHMARK = "agents", "service_account", "benchmark"
_GROUPS = (_AGENT, _SERVICE_ACCOUNT, _BENCHMARK)


# Rows that are an agent's: not the service account's, and not a benchmark's.
_AN_AGENTS = and_(
    or_(AccessEvent.role.is_(None), AccessEvent.role != ROLE_SERVICE),
    or_(AccessEvent.purpose.is_(None), AccessEvent.purpose != BENCHMARK),
)
_SUCCEEDED = AccessEvent.status_code < 400


@dataclass(frozen=True)
class _Caller:
    """Who made a call, for telling whether two calls were made by the same one."""

    key_id: UUID | None
    user_id: UUID | None


def _caller(key_id: UUID | None, user_id: UUID | None) -> _Caller:
    """A key is a caller of its own, whoever owns it. Without a key, the caller is the user:
    that is a package set up with a signed-in token."""
    return _Caller(key_id, None) if key_id is not None else _Caller(None, user_id)


@dataclass(frozen=True)
class _Start:
    at: datetime
    caller: _Caller
    project_id: UUID | None


def _periods(now: datetime, weeks: int, start: date | None) -> list[tuple[datetime, datetime]]:
    """The seven-day periods asked for, oldest first, leaving out any that has not begun."""
    if start is None:
        this_monday = now.date() - timedelta(days=now.weekday())
        start = this_monday - timedelta(weeks=weeks - 1)
    elif start < EARLIEST_START:
        raise ValueError(f"start must be {EARLIEST_START.isoformat()} or later")
    periods = []
    begins = datetime.combine(start, time.min)
    while len(periods) < weeks and begins <= now:
        periods.append((begins, begins + timedelta(weeks=1)))
        begins = periods[-1][1]
    return periods


def _grouped(begins: datetime, ends: datetime) -> Any:
    """The period's counted calls, each with the group it belongs to.

    The group is worked out once, here, and the queries below group by its column. Grouping
    by the expression itself fails on PostgreSQL, which sees two different sets of values.
    """
    group = case(
        (AccessEvent.role == ROLE_SERVICE, _SERVICE_ACCOUNT),
        (AccessEvent.purpose == BENCHMARK, _BENCHMARK),
        else_=_AGENT,
    )
    return (
        select(
            group.label("grp"),
            AccessEvent.kind.label("kind"),
            AccessEvent.client.label("client"),
            case((_SUCCEEDED, 1), else_=0).label("succeeded"),
        )
        .where(AccessEvent.occurred_at >= begins, AccessEvent.occurred_at < ends)
        .subquery()
    )


def _calls_by_kind(db: Session, begins: datetime, ends: datetime) -> list[Any]:
    """One row for each group and kind that was called. The kinds are the API's own, and few."""
    calls = _grouped(begins, ends)
    return list(
        db.execute(
            select(calls.c.grp, calls.c.kind, func.count().label("calls"), func.sum(calls.c.succeeded).label("succeeded"))
            .group_by(calls.c.grp, calls.c.kind)
        )
    )


def _busiest_clients(db: Session, begins: datetime, ends: datetime) -> list[Any]:
    """Each group's busiest clients, and how many names the group had in all.

    The database counts and ranks. Only the named clients come back, so a caller that sends
    a new name with every call costs the review nothing in memory. Clients with as many
    calls are ranked by name, one that sent no name first.
    """
    calls = _grouped(begins, ends)
    number = func.count()
    ranked = (
        select(
            calls.c.grp.label("grp"),
            calls.c.client.label("client"),
            number.label("calls"),
            func.row_number()
            .over(partition_by=calls.c.grp, order_by=(number.desc(), func.coalesce(calls.c.client, "").asc()))
            .label("place"),
            func.count().over(partition_by=calls.c.grp).label("names"),
        )
        .group_by(calls.c.grp, calls.c.client)
        .subquery()
    )
    return list(
        db.execute(
            select(ranked.c.grp, ranked.c.client, ranked.c.calls, ranked.c.place, ranked.c.names)
            .where(ranked.c.place <= CLIENTS_NAMED)
            .order_by(ranked.c.grp, ranked.c.place)
        )
    )


def _call_groups(db: Session, begins: datetime, ends: datetime) -> dict[str, CallGroup]:
    calls = dict.fromkeys(_GROUPS, 0)
    succeeded = dict.fromkeys(_GROUPS, 0)
    by_kind: dict[str, dict[str, int]] = {name: {} for name in _GROUPS}
    for group, kind, count, ok in _calls_by_kind(db, begins, ends):
        calls[group] += count
        succeeded[group] += int(ok or 0)
        by_kind[group][kind] = count
    named: dict[str, list[ClientCalls]] = {name: [] for name in _GROUPS}
    names = dict.fromkeys(_GROUPS, 0)
    for row in _busiest_clients(db, begins, ends):
        named[row.grp].append(ClientCalls(client=row.client, calls=row.calls))
        names[row.grp] = row.names

    def group(name: str) -> CallGroup:
        counted = by_kind[name]
        # The fixed names first and in their order; then any name a later version stored.
        kinds = {kind: counted[kind] for kind in KINDS if kind in counted}
        kinds.update({kind: count for kind, count in sorted(counted.items()) if kind not in kinds})
        return CallGroup(
            calls=calls[name],
            succeeded=succeeded[name],
            by_kind=kinds,
            by_client=named[name],
            other_clients=OtherClients(
                names=names[name] - len(named[name]),
                calls=calls[name] - sum(entry.calls for entry in named[name]),
            ),
        )

    return {name: group(name) for name in _GROUPS}


def _table(agents: CallGroup) -> dict[str, int]:
    """The agents' calls in each row of the table. A row nobody called is there, with none."""
    return {name: sum(agents.by_kind.get(kind, 0) for kind in kinds) for name, _, kinds in TABLE_ROWS}


def _mission_waits(db: Session, begins: datetime, ends: datetime) -> MissionWaits:
    tool_call = func.nullif(AccessEvent.tool_call, "")
    status_requests, missions, named, unnamed = (
        db.query(
            func.count(),
            func.count(distinct(AccessEvent.mission_id)),
            func.count(distinct(tool_call)),
            func.sum(case((tool_call.is_(None), 1), else_=0)),
        )
        .filter(
            AccessEvent.occurred_at >= begins,
            AccessEvent.occurred_at < ends,
            AccessEvent.kind == "mission_status",
            AccessEvent.mission_id.isnot(None),
            _SUCCEEDED,
            _AN_AGENTS,
        )
        .one()
    )
    # A request that named no tool call was a tool call of its own.
    tool_calls = int(named or 0) + int(unnamed or 0)
    return MissionWaits(
        missions=missions,
        status_requests=status_requests,
        tool_calls=tool_calls,
        tool_calls_per_mission=round(tool_calls / missions, 2) if missions else None,
    )


def _tokens(db: Session, begins: datetime, ends: datetime) -> list[TokensOfKind]:
    rows = (
        db.query(UsageRecord.kind, func.count(), func.coalesce(func.sum(UsageRecord.total_tokens), 0))
        .filter(UsageRecord.recorded_at >= begins, UsageRecord.recorded_at < ends)
        .group_by(UsageRecord.kind)
        .order_by(UsageRecord.kind)
        .all()
    )
    return [TokensOfKind(kind=kind, records=records, total_tokens=int(total)) for kind, records, total in rows]


def _submitted_missions(db: Session, begins: datetime, ends: datetime) -> list[_Start]:
    rows = (
        db.query(AccessEvent.occurred_at, AccessEvent.key_id, AccessEvent.user_id, AccessEvent.project_id)
        .filter(
            AccessEvent.occurred_at >= begins,
            AccessEvent.occurred_at < ends,
            AccessEvent.kind.in_(SUBMIT_KINDS),
            _SUCCEEDED,
            _AN_AGENTS,
        )
        .all()
    )
    return [_Start(at, _caller(key_id, user_id), project_id) for at, key_id, user_id, project_id in rows]


def _captured_by_an_agent(origin: str | None, writer_kind: str | None, writer_client: str | None) -> bool:
    """Whether an agent captured this entry.

    The entry has to have come through the capture route: what the DeepSearch worker
    delivers for a mission is written with a key too, the service account's, and the
    mission's submit is already that research start. Then the rule is the one that decides
    which calls are counted: a key, or the package's own name.
    """
    if origin != MCP_AGENT_ORIGIN:
        return False
    if writer_kind == KEY:
        return True
    return writer_kind == SIGNED_IN and bool(writer_client) and writer_client.startswith(PACKAGE_CLIENT)


def _first_entries(db: Session, begins: datetime, ends: datetime) -> list[Any]:
    """The entries that sessions began with in the period, both of its ends included.

    A session is a project's session key, and it began when its earliest entry was written.
    The database works out each session's earliest time, in one pass over the ledger, and
    hands over only the entries written at that time: one for a session, or several where
    one call wrote them at the same microsecond. They come in the order they were written
    and then by id, so that whoever reads them can take the first of such a tie.
    """
    earliest = func.min(LedgerEntry.created_at)
    began = (
        select(
            LedgerEntry.project_id.label("project_id"),
            LedgerEntry.session_key.label("session_key"),
            earliest.label("began_at"),
        )
        .group_by(LedgerEntry.project_id, LedgerEntry.session_key)
        .having(earliest >= begins, earliest <= ends)
        .subquery()
    )
    return (
        db.query(
            LedgerEntry.project_id,
            LedgerEntry.session_key,
            LedgerEntry.created_at,
            LedgerEntry.origin,
            LedgerEntry.writer_kind,
            LedgerEntry.writer_key_id,
            LedgerEntry.writer_client,
            LedgerEntry.owner_id,
        )
        .join(
            began,
            and_(
                LedgerEntry.project_id == began.c.project_id,
                LedgerEntry.session_key == began.c.session_key,
                LedgerEntry.created_at == began.c.began_at,
            ),
        )
        .order_by(LedgerEntry.created_at, LedgerEntry.id)
        .all()
    )


@dataclass(frozen=True)
class _CaptureCall:
    arrived: datetime
    ended: datetime
    key_id: UUID | None
    user_id: UUID | None


class _CaptureCalls:
    """One project's counted capture calls, in the order they arrived."""

    def __init__(self) -> None:
        self._calls: list[_CaptureCall] = []
        self._arrivals: list[datetime] = []
        # For each call, the latest end among it and those before it.
        self._ended_by: list[datetime] = []

    def add(self, call: _CaptureCall) -> None:
        self._calls.append(call)
        self._arrivals.append(call.arrived)
        self._ended_by.append(max(call.ended, self._ended_by[-1]) if self._ended_by else call.ended)

    def that_wrote(
        self, written_at: datetime, writer_kind: str | None, writer_key_id: UUID | None, owner_id: UUID | None,
    ) -> _CaptureCall | None:
        """The call an entry was written by: the latest one by its writer that had arrived
        and was still under way when the entry was written."""
        arrived_by_then = bisect.bisect_right(self._arrivals, written_at)
        for index in range(arrived_by_then - 1, -1, -1):
            if self._ended_by[index] + CLOCK_SLACK < written_at:
                return None  # This call and every one before it had ended.
            call = self._calls[index]
            if call.ended + CLOCK_SLACK < written_at:
                continue
            if writer_kind == KEY:
                if writer_key_id is not None and call.key_id == writer_key_id:
                    return call
            elif call.key_id is None and (owner_id is None or call.user_id == owner_id):
                # Written with a signed-in token. An entry keeps its owner only while the
                # account exists; without one, a token's call at that moment is taken.
                return call
        return None


def _session_starts(db: Session, begins: datetime, ends: datetime) -> list[_Start]:
    """The evidence sessions agents began in the period, each dated at its call's arrival.

    The count is read first: an agent's successful capture calls that wrote at least one
    entry. Then the ledger is asked which sessions began while those calls were under way,
    and each such session an agent captured is matched to the call that wrote its earliest
    entry. A session with no such call in the count is not a start.
    """
    rows = (
        db.query(
            AccessEvent.occurred_at,
            AccessEvent.duration_ms,
            AccessEvent.key_id,
            AccessEvent.user_id,
            AccessEvent.project_id,
        )
        .filter(
            AccessEvent.occurred_at >= begins,
            AccessEvent.occurred_at < ends,
            AccessEvent.kind == CAPTURE_KIND,
            AccessEvent.result_count >= 1,
            AccessEvent.project_id.isnot(None),
            _SUCCEEDED,
            _AN_AGENTS,
        )
        .order_by(AccessEvent.occurred_at)
        .all()
    )
    if not rows:
        return []
    on_project: dict[UUID, _CaptureCalls] = defaultdict(_CaptureCalls)
    first_arrival = last_end = rows[0][0]
    for arrived, duration_ms, key_id, user_id, project_id in rows:
        call = _CaptureCall(arrived, arrived + timedelta(milliseconds=duration_ms or 0), key_id, user_id)
        on_project[project_id].add(call)
        last_end = max(last_end, call.ended)

    starts: list[_Start] = []
    seen: set[tuple[UUID, str]] = set()
    # An entry is written after its call arrived, so one written after the period's end can
    # still belong to a call that arrived inside it.
    for project_id, session_key, written_at, origin, writer_kind, writer_key_id, writer_client, owner_id in (
        _first_entries(db, first_arrival, last_end + CLOCK_SLACK)
    ):
        # Entries one call wrote at the same microsecond begin one session.
        if (project_id, session_key) in seen:
            continue
        seen.add((project_id, session_key))
        if not _captured_by_an_agent(origin, writer_kind, writer_client):
            continue
        calls = on_project.get(project_id)
        call = calls.that_wrote(written_at, writer_kind, writer_key_id, owner_id) if calls else None
        if call is not None:
            starts.append(_Start(call.arrived, _caller(call.key_id, call.user_id), project_id))
    return starts


def _preceded_by_recall(db: Session, starts: list[_Start]) -> list[bool]:
    """For each start, whether its caller made a successful recall call on its project in
    the hour before it.

    The recall calls are read one at a time and not kept, since a caller may have made any
    number of them. What is kept is the starts, and each is a mission or a session.
    """
    preceded = [False] * len(starts)
    if not starts:
        return preceded
    of_caller: dict[_Caller, list[tuple[datetime, int]]] = defaultdict(list)
    for index, start in enumerate(starts):
        of_caller[start.caller].append((start.at, index))
    for theirs in of_caller.values():
        theirs.sort()
    recall_calls = (
        db.query(
            AccessEvent.occurred_at,
            AccessEvent.kind,
            AccessEvent.key_id,
            AccessEvent.user_id,
            AccessEvent.project_id,
        )
        .filter(
            AccessEvent.occurred_at >= min(start.at for start in starts) - RECALL_WINDOW,
            AccessEvent.occurred_at < max(start.at for start in starts),
            AccessEvent.kind.in_(RECALL_KINDS),
            _SUCCEEDED,
            _AN_AGENTS,
        )
        .yield_per(_READ_AT_A_TIME)
    )
    for at, kind, key_id, user_id, project_id in recall_calls:
        theirs = of_caller.get(_caller(key_id, user_id))
        if not theirs:
            continue
        # Only a document search can be made across every project the caller may read.
        on_every_project = project_id is None and kind == "document_search"
        # The caller's starts this call came before, by no more than the hour.
        after_it = bisect.bisect_right(theirs, (at, len(starts)))
        for place in range(after_it, len(theirs)):
            start_at, index = theirs[place]
            if start_at - RECALL_WINDOW > at:
                break
            if on_every_project or (project_id is not None and project_id == starts[index].project_id):
                preceded[index] = True
    return preceded


def _ledger_searches_that_found(db: Session, begins: datetime, ends: datetime) -> int:
    """Agents' successful ledger searches that returned an entry. A search read on through
    its pages is one search, so only first pages are counted."""
    found = (
        db.query(func.count())
        .select_from(AccessEvent)
        .filter(
            AccessEvent.occurred_at >= begins,
            AccessEvent.occurred_at < ends,
            AccessEvent.kind == "ledger_search",
            AccessEvent.page == 1,
            AccessEvent.result_count >= 1,
            _SUCCEEDED,
            _AN_AGENTS,
        )
        .scalar()
    )
    return int(found or 0)


def _week(
    db: Session,
    begins: datetime,
    ends: datetime,
    now: datetime,
    begun: list[_Start],
    counted_since: datetime | None,
) -> UsageWeek:
    groups = _call_groups(db, begins, ends)
    submits = _submitted_missions(db, begins, ends)
    sessions = [start for start in begun if begins <= start.at < ends]
    starts = submits + sessions
    # Whether recall came first can be said only of a start whose hour before was counted whole.
    with_their_hour = [
        start for start in starts if counted_since is not None and start.at - RECALL_WINDOW >= counted_since
    ]
    preceded = sum(_preceded_by_recall(db, with_their_hour))
    found = _ledger_searches_that_found(db, begins, ends)

    return UsageWeek(
        start=begins.date(),
        end=ends.date(),
        complete=ends <= now,
        counted_from_start=counted_since is not None and counted_since <= begins,
        agents=groups[_AGENT],
        service_account=groups[_SERVICE_ACCOUNT],
        benchmark=groups[_BENCHMARK],
        rows=_table(groups[_AGENT]),
        mission_waits=_mission_waits(db, begins, ends),
        tokens=_tokens(db, begins, ends),
        research_starts=ResearchStarts(
            mission_submits=len(submits), evidence_sessions=len(sessions), total=len(starts),
        ),
        recall_before_research=RecallBeforeResearch(
            starts=len(with_their_hour),
            preceded_by_recall=preceded,
            share=round(preceded / len(with_their_hour), 4) if with_their_hour else None,
        ),
        ledger_recall_per_research_start=LedgerRecallPerResearchStart(
            ledger_searches_with_results=found,
            research_starts=len(starts),
            per_research_start=round(found / len(starts), 4) if starts else None,
        ),
    )


def usage_review(
    db: Session,
    *,
    weeks: int = DEFAULT_WEEKS,
    start: date | None = None,
    now: datetime | None = None,
) -> UsageReviewResponse:
    """The review for ``weeks`` seven-day periods.

    With no ``start`` they are calendar weeks, Monday to Monday in UTC, ending with the one
    that holds today. With a ``start`` they run from that day, which is how the weeks since
    counting began are read.
    """
    now = now or datetime.utcnow()
    periods = _periods(now, weeks, start)
    counted_since = db.query(func.min(AccessEvent.occurred_at)).scalar()
    # Found once for all the weeks asked for.
    begun = _session_starts(db, periods[0][0], periods[-1][1]) if periods else []
    return UsageReviewResponse(
        generated_at=now,
        counted_since=counted_since,
        kept_days=KEEP_DAYS,
        query_text_stored=settings.access_events_store_query,
        table_rows=[TableRow(row=name, label=label, kinds=list(kinds)) for name, label, kinds in TABLE_ROWS],
        weeks=[_week(db, begins, ends, now, begun, counted_since) for begins, ends in periods],
    )
