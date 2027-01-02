"""The usage review: what agents did, week by week, read from the counted calls (S69-READS).

Three groups of calls are kept apart. The service account's are the DeepSearch worker's.
A benchmark's are those sent with the benchmark label. Everything else that was counted is
an agent's.

Two figures say whether agents look at what is already known before they start new
research. A research start is a mission an agent submitted, or an evidence session an
agent began: the earliest ledger entry under a project's session key, when an agent
captured it. What the DeepSearch worker delivers for a mission is not a second start.
A recall call is a ledger search, a document search or an ask.

- Recall before research: the share of research starts whose caller made a successful
  recall call on the same project in the sixty minutes before.
- Ledger recall per research start: successful ledger searches that returned at least
  one entry, divided by research starts. A search read on through its pages is one search.

The ledger is older than the count, and rows of the count are removed after 180 days. So
a week may have been counted only in part, and says so. A research start is one only when
it was made while calls were being counted: a session from before that has no searches to
be set against.

Read side only. Nothing here limits, blocks or bills.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, case, func, or_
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
RECALL_KINDS = ("ledger_search", "document_search", "ask")
RECALL_WINDOW = timedelta(minutes=60)

_AGENT, _SERVICE_ACCOUNT, _BENCHMARK = "agents", "service_account", "benchmark"


def _group_of(role: str | None, purpose: str | None) -> str:
    if role == ROLE_SERVICE:
        return _SERVICE_ACCOUNT
    return _BENCHMARK if purpose == BENCHMARK else _AGENT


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


def _call_groups(db: Session, begins: datetime, ends: datetime) -> dict[str, CallGroup]:
    rows = (
        db.query(
            AccessEvent.kind,
            AccessEvent.client,
            AccessEvent.role,
            AccessEvent.purpose,
            func.count(),
            func.sum(case((_SUCCEEDED, 1), else_=0)),
        )
        .filter(AccessEvent.occurred_at >= begins, AccessEvent.occurred_at < ends)
        .group_by(AccessEvent.kind, AccessEvent.client, AccessEvent.role, AccessEvent.purpose)
        .all()
    )
    calls: dict[str, int] = Counter()
    succeeded: dict[str, int] = Counter()
    by_kind: dict[str, Counter] = defaultdict(Counter)
    by_client: dict[str, dict[str | None, Counter]] = defaultdict(lambda: defaultdict(Counter))
    for kind, client, role, purpose, count, ok in rows:
        group = _group_of(role, purpose)
        calls[group] += count
        succeeded[group] += int(ok or 0)
        by_kind[group][kind] += count
        by_client[group][client][kind] += count

    def group(name: str) -> CallGroup:
        clients = [
            ClientCalls(client=client, calls=sum(kinds.values()), by_kind=dict(sorted(kinds.items())))
            for client, kinds in by_client[name].items()
        ]
        clients.sort(key=lambda entry: (-entry.calls, entry.client or ""))
        named, others = clients[:CLIENTS_NAMED], clients[CLIENTS_NAMED:]
        # The fixed names first and in their order; then any name a later version stored.
        kinds = {kind: by_kind[name][kind] for kind in KINDS if kind in by_kind[name]}
        kinds.update({kind: count for kind, count in sorted(by_kind[name].items()) if kind not in kinds})
        return CallGroup(
            calls=calls[name],
            succeeded=succeeded[name],
            by_kind=kinds,
            by_client=named,
            other_clients=OtherClients(names=len(others), calls=sum(entry.calls for entry in others)),
        )

    return {name: group(name) for name in (_AGENT, _SERVICE_ACCOUNT, _BENCHMARK)}


def _table(agents: CallGroup) -> list[TableRow]:
    rows = []
    for name, label, kinds in TABLE_ROWS:
        counts = {kind: agents.by_kind[kind] for kind in kinds if kind in agents.by_kind}
        rows.append(TableRow(row=name, label=label, calls=sum(counts.values()), kinds=counts))
    return rows


def _mission_waits(db: Session, begins: datetime, ends: datetime) -> MissionWaits:
    rows = (
        db.query(AccessEvent.mission_id, AccessEvent.tool_call)
        .filter(
            AccessEvent.occurred_at >= begins,
            AccessEvent.occurred_at < ends,
            AccessEvent.kind == "mission_status",
            AccessEvent.mission_id.isnot(None),
            _SUCCEEDED,
            _AN_AGENTS,
        )
        .all()
    )
    missions = {mission_id for mission_id, _ in rows}
    named = {tool_call for _, tool_call in rows if tool_call}
    unnamed = sum(1 for _, tool_call in rows if not tool_call)
    tool_calls = len(named) + unnamed
    return MissionWaits(
        missions=len(missions),
        status_requests=len(rows),
        tool_calls=tool_calls,
        tool_calls_per_mission=round(tool_calls / len(missions), 2) if missions else None,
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


def _begun_evidence_sessions(db: Session, begins: datetime, ends: datetime) -> list[_Start]:
    """The evidence sessions agents began in the period.

    A session is a project's session key. It began when its earliest entry was written, and
    it is an agent's start when an agent captured that entry. Only the earliest entries are
    read: one row for each session that began in the period, however long the ledger is.
    """
    earliest = func.min(LedgerEntry.created_at)
    began = (
        db.query(
            LedgerEntry.project_id.label("project_id"),
            LedgerEntry.session_key.label("session_key"),
            earliest.label("began_at"),
        )
        .group_by(LedgerEntry.project_id, LedgerEntry.session_key)
        .having(earliest >= begins, earliest < ends)
        .subquery()
    )
    entries = (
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
    starts: list[_Start] = []
    seen: set[tuple[Any, str]] = set()
    for project_id, session_key, created_at, origin, writer_kind, writer_key_id, writer_client, owner_id in entries:
        # Entries captured in one call can share their time to the microsecond.
        session = (project_id, session_key)
        if session in seen:
            continue
        seen.add(session)
        if _captured_by_an_agent(origin, writer_kind, writer_client):
            starts.append(_Start(created_at, _caller(writer_key_id, owner_id), project_id))
    return starts


def _recall_calls(db: Session, begins: datetime, ends: datetime) -> list[tuple[Any, ...]]:
    return (
        db.query(
            AccessEvent.occurred_at,
            AccessEvent.kind,
            AccessEvent.key_id,
            AccessEvent.user_id,
            AccessEvent.project_id,
            AccessEvent.result_count,
            AccessEvent.page,
        )
        .filter(
            AccessEvent.occurred_at >= begins - RECALL_WINDOW,
            AccessEvent.occurred_at < ends,
            AccessEvent.kind.in_(RECALL_KINDS),
            _SUCCEEDED,
            _AN_AGENTS,
        )
        .all()
    )


def _preceded_by_recall(start: _Start, recalls: dict[_Caller, list[tuple[datetime, str, UUID | None]]]) -> bool:
    for at, kind, project_id in recalls.get(start.caller, ()):
        if not (start.at - RECALL_WINDOW <= at < start.at):
            continue
        # Only a document search can be made across every project the caller may read.
        on_every_project = project_id is None and kind == "document_search"
        if on_every_project or (project_id is not None and project_id == start.project_id):
            return True
    return False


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

    recalls: dict[_Caller, list[tuple[datetime, str, UUID | None]]] = defaultdict(list)
    ledger_searches_with_results = 0
    for at, kind, key_id, user_id, project_id, result_count, page in _recall_calls(db, begins, ends):
        recalls[_caller(key_id, user_id)].append((at, kind, project_id))
        # A search read on through its pages is one search, so only first pages are counted.
        if kind == "ledger_search" and at >= begins and page == 1 and (result_count or 0) >= 1:
            ledger_searches_with_results += 1
    preceded = sum(1 for start in with_their_hour if _preceded_by_recall(start, recalls))

    return UsageWeek(
        start=begins.date(),
        end=ends.date(),
        complete=ends <= now,
        fully_counted=counted_since is not None and counted_since <= begins,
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
            ledger_searches_with_results=ledger_searches_with_results,
            research_starts=len(starts),
            per_research_start=round(ledger_searches_with_results / len(starts), 4) if starts else None,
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
    begun: list[_Start] = []
    if periods and counted_since is not None:
        # Found once for the whole span, and only from the moment calls were being counted.
        begun = _begun_evidence_sessions(db, max(periods[0][0], counted_since), periods[-1][1])
    return UsageReviewResponse(
        generated_at=now,
        counted_since=counted_since,
        kept_days=KEEP_DAYS,
        query_text_stored=settings.access_events_store_query,
        weeks=[_week(db, begins, ends, now, begun, counted_since) for begins, ends in periods],
    )
