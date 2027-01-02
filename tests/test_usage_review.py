"""The usage review: what agents did, week by week, from the counted calls.

It answers what could only be read from request logs before: how many calls of each kind
agents made, from which clients, how many tool calls a mission wait took, and two figures
about whether agents look at what is already known before starting new research.

The service account's calls and benchmark runs are shown apart and never mixed into the
agents' numbers. Only an administrator may read the review.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.access_events import BENCHMARK, KEEP_DAYS, KINDS, OTHER
from app.core.attribution import KEY, SIGNED_IN
from app.core.config import settings
from app.core.security import (
    ROLE_ADMIN,
    ROLE_MEMBER,
    ROLE_OWNER,
    ROLE_SERVICE,
    ROLE_VIEWER,
    create_access_token,
    generate_api_key,
    get_key_prefix,
    hash_api_key,
)
from app.main import app
from app.models.access_event import AccessEvent
from app.models.api_key import APIKey
from app.models.evidence_ledger import LedgerEntry, LedgerSource
from app.models.project import Project
from app.models.space_member import SpaceMember
from app.models.usage_record import UsageRecord
from app.models.user import User
from app.models.workspace import Workspace
from app.services.usage_review import (
    CLIENTS_NAMED,
    EARLIEST_START,
    TABLE_ROWS,
    _busiest_clients,
    _first_entries,
    usage_review,
)

API = settings.api_v1_prefix
PACKAGE = "tracelab-mcp/2.2.2 (darwin)"
OLDER_PACKAGE = "node"
BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15"
_HASH = "placeholder-not-a-real-hash"

# A Wednesday. Its week runs from Monday 2027-01-04 to Monday 2027-01-11.
NOW = datetime(2027, 1, 6, 15, 30)
WEEK = datetime(2027, 1, 4)
MIDWEEK = datetime(2027, 1, 5, 12, 0)
# Long before any week these tests ask about.
COUNTING_BEGAN = WEEK - timedelta(days=60)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def _user(db, email: str, role: str = ROLE_MEMBER) -> User:
    user = User(email=email, display_name=email.split("@")[0], password_hash=_HASH, role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _token(user: User, client_name: str = BROWSER) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}", "User-Agent": client_name}


def _key(db, user: User, *, client_name: str = PACKAGE):
    plain = generate_api_key()
    row = APIKey(user_id=user.id, name="Research agent", key_hash=hash_api_key(plain), key_prefix=get_key_prefix(plain))
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"X-API-Key": plain, "User-Agent": client_name}, row


def _project(db, member: User, *, name: str = "Review project") -> Project:
    space = Workspace(name=f"{name} space")
    db.add(space)
    db.commit()
    db.refresh(space)
    db.add(SpaceMember(workspace_id=space.id, user_id=member.id))
    project = Project(name=name, workspace_id=space.id, owner_id=member.id)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


class Agent:
    """A caller as the rows name one: a user, and the key it calls with."""

    def __init__(self, *, with_key: bool = True, role: str = ROLE_MEMBER, client: str | None = PACKAGE):
        self.user_id = uuid4()
        self.key_id = uuid4() if with_key else None
        self.role = role
        self.client = client


def _event(db, kind: str, at: datetime, agent: Agent | None = None, **extra) -> AccessEvent:
    agent = agent if agent is not None else Agent()
    values = {
        "occurred_at": at,
        "kind": kind,
        "method": "GET",
        "status_code": 200,
        "signed_in_by": KEY if agent.key_id else SIGNED_IN,
        "key_id": agent.key_id,
        "user_id": agent.user_id,
        "role": agent.role,
        "client": agent.client,
        # As the routes leave it: a ledger search or list always says which page it was.
        "page": 1 if kind in ("ledger_search", "ledger_list") else None,
    }
    values.update(extra)
    row = AccessEvent(**values)
    db.add(row)
    db.commit()
    return row


def _entry(
    db,
    project: Project,
    session_key: str,
    at: datetime,
    agent: Agent | None = None,
    *,
    origin: str = "mcp-agent",
    writer_kind: str | None = KEY,
    writer_client: str | None = PACKAGE,
    owner_id=None,
    counted: bool | None = None,
    arrived: datetime | None = None,
    took_ms: int = 25,
    **capture,
) -> LedgerEntry:
    """A ledger entry written at ``at``, and the count row of the capture call that wrote it.

    The row is there whenever the call would have been counted: an agent's capture, made
    with a key or by the package with a signed-in token. ``counted=False`` leaves it out,
    as when the row could not be written. The call arrived at ``arrived``, by default the
    moment the entry was written, and took ``took_ms``.
    """
    agent = agent if agent is not None else Agent()
    source = LedgerSource(
        project_id=project.id,
        source_url=f"https://example.com/{uuid4().hex}",
        source_url_hash=uuid4().hex + uuid4().hex,
        first_seen_at=at,
        last_seen_at=at,
        sighting_count=1,
    )
    db.add(source)
    db.flush()
    entry = LedgerEntry(
        project_id=project.id,
        session_key=session_key,
        origin=origin,
        claim="A claim",
        source_url=source.source_url,
        source_id=source.id,
        disposition="supporting",
        created_at=at,
        updated_at=at,
        writer_kind=writer_kind,
        writer_key_id=agent.key_id if writer_kind == KEY else None,
        writer_client=writer_client,
        owner_id=owner_id,
    )
    db.add(entry)
    db.commit()
    by_the_package = writer_kind == SIGNED_IN and (writer_client or "").startswith("tracelab-mcp/")
    if counted is None:
        counted = origin == "mcp-agent" and (writer_kind == KEY or by_the_package)
    if counted:
        caller = agent
        if writer_kind != KEY:
            caller = Agent(with_key=False, client=writer_client)
            caller.user_id = owner_id or agent.user_id
        values = {"project_id": project.id, "status_code": 201, "result_count": 1, "duration_ms": took_ms, "method": "POST"}
        values.update(capture)
        _event(db, "evidence_capture", arrived or at, caller, **values)
    return entry


@pytest.fixture
def counted_for_months(db_session):
    """Counting began long ago, so every week asked about was counted whole."""
    _event(db_session, OTHER, COUNTING_BEGAN, Agent(role=ROLE_SERVICE, client="python-httpx/0.28.1"))


def _review(db, **options) -> dict:
    options.setdefault("now", NOW)
    return usage_review(db, **options).model_dump(mode="json")


def _this_week(db, **options) -> dict:
    return _review(db, weeks=1, **options)["weeks"][0]


# --------------------------------------------------------------------------- weeks


class TestWeeks:
    def test_the_answer_is_the_last_four_weeks_monday_to_monday_oldest_first(self, db_session):
        review = _review(db_session)

        assert [(week["start"], week["end"]) for week in review["weeks"]] == [
            ("2026-12-14", "2026-12-21"),
            ("2026-12-21", "2026-12-28"),
            ("2026-12-28", "2027-01-04"),
            ("2027-01-04", "2027-01-11"),
        ]
        assert [week["complete"] for week in review["weeks"]] == [True, True, True, False]

    def test_on_a_monday_the_new_week_has_begun(self, db_session):
        review = _review(db_session, now=datetime(2027, 1, 11, 0, 0), weeks=2)

        assert [(week["start"], week["complete"]) for week in review["weeks"]] == [
            ("2027-01-04", True),
            ("2027-01-11", False),
        ]

    def test_weeks_can_be_counted_from_a_given_day(self, db_session):
        """The stop rule's weeks run from the day counting began, which need not be a Monday."""
        review = _review(db_session, start=date(2026, 12, 26), weeks=2)

        assert [(week["start"], week["end"], week["complete"]) for week in review["weeks"]] == [
            ("2026-12-26", "2027-01-02", True),
            ("2027-01-02", "2027-01-09", False),
        ]

    def test_a_week_that_has_not_begun_is_left_out(self, db_session):
        review = _review(db_session, start=date(2027, 1, 2), weeks=4)

        assert [week["start"] for week in review["weeks"]] == ["2027-01-02"]

    def test_asked_from_a_day_that_has_not_come_there_are_no_weeks(self, db_session):
        assert _review(db_session, start=date(2027, 2, 1), weeks=4)["weeks"] == []

    def test_a_first_day_at_the_end_of_the_calendar_has_simply_not_come(self, db_session):
        assert _review(db_session, start=date.max, weeks=26)["weeks"] == []

    def test_a_first_day_from_before_anything_could_have_been_counted_is_a_mistake(self, db_session):
        with pytest.raises(ValueError, match="2020-01-01"):
            _review(db_session, start=EARLIEST_START - timedelta(days=1))

        assert [week["start"] for week in _review(db_session, start=EARLIEST_START, weeks=1)["weeks"]] == ["2020-01-01"]

    def test_a_call_on_the_boundary_belongs_to_the_week_it_opens(self, db_session):
        _event(db_session, OTHER, WEEK)
        _event(db_session, OTHER, WEEK - timedelta(microseconds=1))

        review = _review(db_session, weeks=2)

        assert [week["agents"]["calls"] for week in review["weeks"]] == [1, 1]

    def test_the_answer_says_what_it_rests_on(self, db_session):
        assert _review(db_session)["counted_since"] is None

        _event(db_session, OTHER, MIDWEEK)
        _event(db_session, OTHER, MIDWEEK - timedelta(days=40))
        review = _review(db_session)

        assert review["counted_since"] == (MIDWEEK - timedelta(days=40)).isoformat()
        assert review["kept_days"] == KEEP_DAYS == 180
        assert review["query_text_stored"] is False
        assert review["generated_at"] == NOW.isoformat()


# --------------------------------------------------------------------------- calls


class TestCalls:
    def test_agent_calls_are_counted_by_kind_in_a_fixed_order_without_the_kinds_nobody_called(self, db_session):
        agent = Agent()
        for kind, times in ((OTHER, 2), ("ask", 1), ("evidence_capture", 3), ("mission_status", 5)):
            for _ in range(times):
                _event(db_session, kind, MIDWEEK, agent)
        _event(db_session, "mission_status", MIDWEEK, agent, status_code=404)

        agents = _this_week(db_session)["agents"]

        assert agents["calls"] == 12
        assert agents["succeeded"] == 11
        assert agents["by_kind"] == {"mission_status": 6, "evidence_capture": 3, "ask": 1, OTHER: 2}
        assert list(agents["by_kind"]) == [kind for kind in KINDS if kind in agents["by_kind"]]

    def test_a_kind_stored_by_a_later_version_is_counted_after_the_known_ones(self, db_session):
        _event(db_session, "a_kind_not_yet_known", MIDWEEK)
        _event(db_session, OTHER, MIDWEEK)

        assert list(_this_week(db_session)["agents"]["by_kind"].items()) == [(OTHER, 1), ("a_kind_not_yet_known", 1)]

    def test_agent_calls_are_counted_by_client_busiest_first(self, db_session):
        newer, older = Agent(client=PACKAGE), Agent(client=OLDER_PACKAGE)
        for _ in range(2):
            _event(db_session, "mission_status", MIDWEEK, older)
        _event(db_session, "ask", MIDWEEK, older)
        _event(db_session, "ask", MIDWEEK, newer)
        _event(db_session, OTHER, MIDWEEK, Agent(client=None))
        _event(db_session, OTHER, MIDWEEK, Agent(client=None))

        by_client = _this_week(db_session)["agents"]["by_client"]

        assert by_client == [
            {"client": OLDER_PACKAGE, "calls": 3},
            {"client": None, "calls": 2},
            {"client": PACKAGE, "calls": 1},
        ]
        assert _this_week(db_session)["agents"]["other_clients"] == {"names": 0, "calls": 0}

    def test_clients_with_as_many_calls_are_named_in_the_order_of_their_names(self, db_session):
        for name in ("zeta/1.0", None, "alpha/1.0", "mid/1.0"):
            for _ in range(2):
                _event(db_session, OTHER, MIDWEEK, Agent(client=name))
        for _ in range(3):
            _event(db_session, OTHER, MIDWEEK, Agent(client="busiest/1.0"))

        by_client = _this_week(db_session)["agents"]["by_client"]

        # A caller that sent no name comes first among its equals.
        assert [entry["client"] for entry in by_client] == ["busiest/1.0", None, "alpha/1.0", "mid/1.0", "zeta/1.0"]

    def test_when_the_tenth_place_is_tied_the_names_decide_who_is_named(self, db_session):
        for number in range(12):
            _event(db_session, OTHER, MIDWEEK, Agent(client=f"agent-{11 - number:02d}/1.0"))

        agents = _this_week(db_session)["agents"]

        assert [entry["client"] for entry in agents["by_client"]] == [f"agent-{number:02d}/1.0" for number in range(10)]
        assert agents["other_clients"] == {"names": 2, "calls": 2}

    def test_the_database_hands_over_the_named_clients_and_no_more(self, db_session):
        """A caller chooses its name, and can send a new one with every call. What the review
        holds in memory must not grow with the names."""
        db_session.add_all(
            AccessEvent(
                occurred_at=MIDWEEK, kind=OTHER, method="GET", status_code=200, signed_in_by=KEY,
                key_id=uuid4(), user_id=uuid4(), role=ROLE_MEMBER, client=f"name-{number:03d}/1.0",
                purpose=BENCHMARK if number % 3 == 0 else None,
            )
            for number in range(300)
        )
        db_session.commit()

        rows = _busiest_clients(db_session, WEEK, WEEK + timedelta(days=7))

        assert sorted((row.grp, row.place) for row in rows) == sorted(
            (group, place) for group in ("agents", "benchmark") for place in range(1, CLIENTS_NAMED + 1)
        )
        assert {row.grp: row.names for row in rows} == {"agents": 200, "benchmark": 100}
        week = _this_week(db_session)
        assert week["agents"]["other_clients"] == {"names": 190, "calls": 190}
        assert week["benchmark"]["other_clients"] == {"names": 90, "calls": 90}

    def test_only_the_busiest_clients_are_named_and_the_rest_are_added_up(self, db_session):
        """A caller chooses the name it sends, so the names are not let grow the answer without end."""
        assert CLIENTS_NAMED == 10
        rows = []
        for number in range(12):
            agent = Agent(client=f"agent-{number:02d}/1.0")
            rows += [
                AccessEvent(
                    occurred_at=MIDWEEK, kind=OTHER, method="GET", status_code=200, signed_in_by=KEY,
                    key_id=agent.key_id, user_id=agent.user_id, role=agent.role, client=agent.client,
                )
                for _ in range(12 - number)
            ]
        db_session.add_all(rows)
        db_session.commit()

        agents = _this_week(db_session)["agents"]

        assert [(entry["client"], entry["calls"]) for entry in agents["by_client"]] == [
            (f"agent-{number:02d}/1.0", 12 - number) for number in range(10)
        ]
        assert agents["other_clients"] == {"names": 2, "calls": 3}
        assert agents["calls"] == 78

    def test_the_service_accounts_calls_are_shown_apart(self, db_session):
        worker = Agent(role=ROLE_SERVICE, client="python-httpx/0.28.1")
        for _ in range(4):
            _event(db_session, OTHER, MIDWEEK, worker)
        _event(db_session, OTHER, MIDWEEK, worker, status_code=403)
        _event(db_session, "ask", MIDWEEK)

        week = _this_week(db_session)

        assert (week["service_account"]["calls"], week["service_account"]["succeeded"]) == (5, 4)
        assert week["service_account"]["by_client"] == [{"client": "python-httpx/0.28.1", "calls": 5}]
        assert week["agents"]["calls"] == 1

    def test_benchmark_runs_are_shown_apart(self, db_session):
        runner = Agent(client="tracelab-bench/1.0")
        for _ in range(30):
            _event(db_session, "ask", MIDWEEK, runner, purpose=BENCHMARK)
        _event(db_session, "ask", MIDWEEK)

        week = _this_week(db_session)

        assert week["benchmark"]["calls"] == 30
        assert week["benchmark"]["by_kind"]["ask"] == 30
        assert week["agents"]["by_kind"]["ask"] == 1

    def test_a_service_account_call_with_the_benchmark_label_is_still_the_service_accounts(self, db_session):
        worker = Agent(role=ROLE_SERVICE, client="python-httpx/0.28.1")
        _event(db_session, OTHER, MIDWEEK, worker, purpose=BENCHMARK)

        week = _this_week(db_session)

        assert (week["service_account"]["calls"], week["benchmark"]["calls"], week["agents"]["calls"]) == (1, 0, 0)

    def test_a_refused_call_is_a_call_and_not_a_success(self, db_session):
        for status_code in (200, 399, 400, 403, 500):
            _event(db_session, OTHER, MIDWEEK, status_code=status_code)

        agents = _this_week(db_session)["agents"]

        assert (agents["calls"], agents["succeeded"]) == (5, 2)

    def test_calls_of_other_weeks_are_not_in_this_one(self, db_session):
        _event(db_session, "ask", WEEK - timedelta(minutes=1))
        _event(db_session, "ask", WEEK + timedelta(days=7))
        _event(db_session, "ask", MIDWEEK)

        assert _this_week(db_session)["agents"]["calls"] == 1


class TestTheTableOfOneWeeksCalls:
    def test_every_agent_row_of_the_plans_table_is_returned_in_its_order(self, db_session):
        review = _review(db_session, weeks=2)

        # What the rows are is said once for the whole answer.
        assert [(row["row"], row["label"], row["kinds"]) for row in review["table_rows"]] == [
            (name, label, list(kinds)) for name, label, kinds in TABLE_ROWS
        ]
        assert len(review["table_rows"]) == 7
        # Each week holds the calls in each row. A row with no calls is still there.
        for week in review["weeks"]:
            assert list(week["rows"].items()) == [(name, 0) for name, _, _ in TABLE_ROWS]

    def test_the_rows_and_their_kinds_are_the_plans(self):
        assert [(name, label, list(kinds)) for name, label, kinds in TABLE_ROWS] == [
            ("waiting", "Agents waiting", ["mission_status"]),
            (
                "writing",
                "Agents writing",
                ["evidence_capture", "session_note", "mission_create", "mission_create_submit", "document_upload",
                 "session_promote"],
            ),
            (
                "reading_documents_and_reports",
                "Agents reading documents and reports",
                ["document_chunks", "document_content", "document", "report"],
            ),
            ("reading_the_ledger", "Agents reading the ledger", ["ledger_list", "ledger_search", "ledger_entry"]),
            ("searching_and_asking", "Agents searching and asking", ["document_search", "ask", "ledger_search"]),
            ("everything_else", "Agents, everything else", ["mission_submit", OTHER]),
            (
                "little_used",
                "The pre-flight check, saved searches, relationship graph, Librarian",
                ["preflight", "saved_search", "relationship_graph", "librarian"],
            ),
        ]

    def test_every_kind_is_in_the_table(self):
        in_the_table = {kind for _, _, kinds in TABLE_ROWS for kind in kinds}
        assert in_the_table == set(KINDS)

    def test_only_a_ledger_search_is_counted_in_two_rows(self):
        seen: dict[str, int] = {}
        for _, _, kinds in TABLE_ROWS:
            for kind in kinds:
                seen[kind] = seen.get(kind, 0) + 1
        assert {kind for kind, times in seen.items() if times > 1} == {"ledger_search"}

    def test_the_rows_hold_the_agents_calls_as_last_weeks_table_did(self, db_session):
        """The numbers of the plan's table for 2026-12-25 to 2027-01-01, route by route."""
        agent = Agent(client=OLDER_PACKAGE)
        last_week = {
            "mission_status": 861,
            "evidence_capture": 310, "session_note": 44, "mission_create": 36, "document_upload": 19,
            "session_promote": 11,
            "document_chunks": 132, "document": 76, "report": 59,
            "ledger_list": 48, "ledger_search": 15, "ledger_entry": 11,
            "document_search": 26, "ask": 20,
            "mission_submit": 41, OTHER: 307,
        }
        db_session.add_all(
            AccessEvent(
                occurred_at=MIDWEEK, kind=kind, method="GET", status_code=200, signed_in_by=KEY,
                key_id=agent.key_id, user_id=agent.user_id, role=agent.role, client=agent.client,
            )
            for kind, times in last_week.items()
            for _ in range(times)
        )
        db_session.commit()
        # Neither of these is an agent's call.
        _event(db_session, "mission_status", MIDWEEK, Agent(role=ROLE_SERVICE))
        _event(db_session, "ask", MIDWEEK, purpose=BENCHMARK)

        week = _this_week(db_session)

        assert week["rows"] == {
            "waiting": 861,
            "writing": 420,
            "reading_documents_and_reports": 267,
            "reading_the_ledger": 74,
            "searching_and_asking": 61,
            "everything_else": 348,
            "little_used": 0,
        }
        assert week["agents"]["calls"] == 2016
        # A ledger search is in two rows, so the rows add up to that many more than the calls.
        assert sum(week["rows"].values()) == 2016 + 15
        # Which of a row's kinds were called is in the agents' calls by kind. Nobody read a
        # document's content, and nobody used what the last row holds.
        by_kind = week["agents"]["by_kind"]
        assert [by_kind.get(kind) for kind in ("document_chunks", "document_content", "document", "report")] == [
            132, None, 76, 59,
        ]
        assert not {"preflight", "saved_search", "relationship_graph", "librarian"} & set(by_kind)


# --------------------------------------------------------------------------- mission waits


class TestToolCallsPerMissionWait:
    def test_tool_calls_are_counted_per_mission_waited_on(self, db_session):
        agent = Agent()
        first, second = uuid4(), uuid4()
        # One tool call that asked five times, then another that asked twice.
        for _ in range(5):
            _event(db_session, "mission_status", MIDWEEK, agent, mission_id=first, tool_call="call-a")
        for _ in range(2):
            _event(db_session, "mission_status", MIDWEEK, agent, mission_id=first, tool_call="call-b")
        # An older package sends no id: each request was a tool call of its own.
        for _ in range(3):
            _event(db_session, "mission_status", MIDWEEK, Agent(client=OLDER_PACKAGE), mission_id=second)

        waits = _this_week(db_session)["mission_waits"]

        assert waits == {"missions": 2, "status_requests": 10, "tool_calls": 5, "tool_calls_per_mission": 2.5}

    def test_only_agents_successful_status_calls_are_waits(self, db_session):
        mission = uuid4()
        _event(db_session, "mission_status", MIDWEEK, mission_id=mission, tool_call="call-a")
        _event(db_session, "mission_status", MIDWEEK, mission_id=uuid4(), status_code=404)
        _event(db_session, "mission_status", MIDWEEK, Agent(role=ROLE_SERVICE), mission_id=uuid4())
        _event(db_session, "mission_status", MIDWEEK, mission_id=uuid4(), purpose=BENCHMARK)
        _event(db_session, OTHER, MIDWEEK, mission_id=uuid4())
        _event(db_session, "mission_status", WEEK - timedelta(days=1), mission_id=uuid4())

        waits = _this_week(db_session)["mission_waits"]

        assert waits == {"missions": 1, "status_requests": 1, "tool_calls": 1, "tool_calls_per_mission": 1.0}

    def test_a_status_call_that_named_no_mission_is_not_a_wait(self, db_session):
        _event(db_session, "mission_status", MIDWEEK, tool_call="call-a")
        _event(db_session, "mission_status", MIDWEEK)

        waits = _this_week(db_session)["mission_waits"]

        assert waits == {"missions": 0, "status_requests": 0, "tool_calls": 0, "tool_calls_per_mission": None}

    def test_with_no_wait_there_is_no_figure(self, db_session):
        assert _this_week(db_session)["mission_waits"] == {
            "missions": 0, "status_requests": 0, "tool_calls": 0, "tool_calls_per_mission": None,
        }


# --------------------------------------------------------------------------- tokens


class TestTokensByKind:
    def test_tokens_are_read_from_the_usage_records_of_the_week(self, db_session):
        def record(kind: str, tokens: int | None, at: datetime) -> None:
            db_session.add(
                UsageRecord(
                    kind=kind, status="completed", attribution="user", total_tokens=tokens,
                    recorded_at=at, updated_at=at,
                )
            )

        record("deepsearch_run", 120_000, MIDWEEK)
        record("deepsearch_run", 80_000, MIDWEEK)
        record("deepsearch_run", None, MIDWEEK)
        record("search_ask", 4_200, MIDWEEK)
        record("librarian_turn", 999, WEEK - timedelta(days=1))
        db_session.commit()

        assert _this_week(db_session)["tokens"] == [
            {"kind": "deepsearch_run", "records": 3, "total_tokens": 200_000},
            {"kind": "search_ask", "records": 1, "total_tokens": 4_200},
        ]

    def test_with_no_usage_records_there_are_no_tokens(self, db_session):
        assert _this_week(db_session)["tokens"] == []


# --------------------------------------------------------------------------- research starts


@pytest.fixture
def project(db_session):
    return _project(db_session, _user(db_session, "owner@example.com"))


@pytest.fixture
def other_project(db_session):
    return _project(db_session, _user(db_session, "other-owner@example.com"), name="Another project")


@pytest.mark.usefixtures("counted_for_months")
class TestResearchStarts:
    def test_a_submitted_mission_is_a_start(self, db_session, project):
        _event(db_session, "mission_submit", MIDWEEK, project_id=project.id)
        _event(db_session, "mission_create_submit", MIDWEEK, project_id=project.id, status_code=201)
        # Made but not submitted, refused, a benchmark's, the worker's, last week's: none is a start.
        _event(db_session, "mission_create", MIDWEEK, project_id=project.id, status_code=201)
        _event(db_session, "mission_submit", MIDWEEK, project_id=project.id, status_code=422)
        _event(db_session, "mission_submit", MIDWEEK, project_id=project.id, purpose=BENCHMARK)
        _event(db_session, "mission_submit", MIDWEEK, Agent(role=ROLE_SERVICE), project_id=project.id)
        _event(db_session, "mission_submit", WEEK - timedelta(hours=1), project_id=project.id)

        assert _this_week(db_session)["research_starts"] == {"mission_submits": 2, "evidence_sessions": 0, "total": 2}

    def test_the_first_entry_an_agent_writes_under_a_session_key_is_a_start(self, db_session, project):
        agent = Agent()
        _entry(db_session, project, "pricing", MIDWEEK, agent)
        _entry(db_session, project, "pricing", MIDWEEK + timedelta(minutes=5), agent)
        _entry(db_session, project, "pricing", MIDWEEK + timedelta(days=1), agent)
        _entry(db_session, project, "suppliers", MIDWEEK + timedelta(hours=2), agent)

        assert _this_week(db_session)["research_starts"] == {"mission_submits": 0, "evidence_sessions": 2, "total": 2}

    def test_entries_written_at_the_same_moment_begin_one_session(self, db_session, project):
        """One capture can write several entries with the same time, to the microsecond."""
        agent = Agent()
        for _ in range(3):
            _entry(db_session, project, "pricing", MIDWEEK, agent)

        assert _this_week(db_session)["research_starts"] == {"mission_submits": 0, "evidence_sessions": 1, "total": 1}

    def test_a_session_begun_in_an_earlier_week_is_not_new(self, db_session, project):
        agent = Agent()
        _entry(db_session, project, "pricing", WEEK - timedelta(days=2), agent)
        _entry(db_session, project, "pricing", MIDWEEK, agent)

        review = _review(db_session, weeks=2)

        assert [week["research_starts"]["evidence_sessions"] for week in review["weeks"]] == [1, 0]

    def test_a_session_begun_before_the_weeks_asked_for_is_not_new_in_them(self, db_session, project):
        """When a session began is read from the whole ledger, not from the weeks in the answer."""
        agent = Agent()
        _entry(db_session, project, "pricing", WEEK - timedelta(days=2), agent)
        _entry(db_session, project, "pricing", MIDWEEK, agent)
        _entry(db_session, project, "long-running", WEEK - timedelta(days=90), agent)
        _entry(db_session, project, "long-running", MIDWEEK + timedelta(hours=1), agent)

        assert _this_week(db_session)["research_starts"]["evidence_sessions"] == 0

    def test_the_same_session_key_in_two_projects_is_two_sessions(self, db_session, project, other_project):
        _entry(db_session, project, "2027-01-05", MIDWEEK)
        _entry(db_session, other_project, "2027-01-05", MIDWEEK)

        assert _this_week(db_session)["research_starts"]["evidence_sessions"] == 2

    def test_a_session_nobodys_agent_began_is_not_a_start(self, db_session, project):
        # A person's in the web app, and one with no writer recorded.
        _entry(db_session, project, "person", MIDWEEK, writer_kind=SIGNED_IN, writer_client=BROWSER)
        _entry(db_session, project, "unknown", MIDWEEK, writer_kind=None, writer_client=None)
        # An agent adding to a session it did not begin does not begin it.
        _entry(db_session, project, "person", MIDWEEK + timedelta(hours=1))

        assert _this_week(db_session)["research_starts"]["evidence_sessions"] == 0

    def test_an_entry_no_agent_captured_is_not_a_start_whatever_call_was_under_way(self, db_session, project):
        """The entry's own record decides first. A capture call by the same writer at the
        same moment does not make an agent's start of an entry that is not an agent's."""
        person = _user(db_session, "person@example.com")
        # A person writes in the web app while the package, set up with their token, captures.
        _entry(
            db_session, project, "written-in-the-web-app", MIDWEEK,
            writer_kind=SIGNED_IN, writer_client=BROWSER, owner_id=person.id, counted=True,
        )
        # The worker was given a person's key, so its calls are counted as an agent's.
        shared = Agent()
        _entry(
            db_session, project, f"deepsearch:{uuid4()}", MIDWEEK + timedelta(hours=1), shared,
            origin="deepsearch-worker", counted=True,
        )

        week = _this_week(db_session)

        assert week["agents"]["by_kind"] == {"evidence_capture": 2}
        assert week["research_starts"]["evidence_sessions"] == 0

    def test_what_the_worker_delivers_is_not_a_second_start(self, db_session, project):
        """A mission's findings arrive written with the service key. The mission's submit is the start."""
        agent = Agent()
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)
        delivered = f"deepsearch:{uuid4()}"
        worker = Agent(role=ROLE_SERVICE, client="python-httpx/0.28.1")
        _entry(db_session, project, delivered, MIDWEEK + timedelta(minutes=20), worker,
               origin="deepsearch-worker", writer_client="python-httpx/0.28.1")
        # An agent adding to what the worker delivered does not begin it either.
        _entry(db_session, project, delivered, MIDWEEK + timedelta(hours=1), agent)

        assert _this_week(db_session)["research_starts"] == {"mission_submits": 1, "evidence_sessions": 0, "total": 1}

    def test_a_package_set_up_with_a_signed_in_token_begins_a_session(self, db_session, project):
        person, another = _user(db_session, "token-user@example.com"), _user(db_session, "another@example.com")
        _entry(
            db_session, project, "token-session", MIDWEEK,
            writer_kind=SIGNED_IN, writer_client=PACKAGE, owner_id=person.id,
        )
        # This entry's own call was not counted. Another person's call at that moment is not it.
        _entry(
            db_session, project, "not-theirs", MIDWEEK + timedelta(hours=1),
            writer_kind=SIGNED_IN, writer_client=PACKAGE, owner_id=person.id, counted=False,
        )
        token_of_another = Agent(with_key=False)
        token_of_another.user_id = another.id
        _event(
            db_session, "evidence_capture", MIDWEEK + timedelta(hours=1), token_of_another,
            project_id=project.id, status_code=201, result_count=1, duration_ms=25,
        )

        assert _this_week(db_session)["research_starts"]["evidence_sessions"] == 1

    def test_a_token_session_whose_owner_is_gone_is_matched_by_the_call_alone(self, db_session, project):
        """An entry keeps its owner only while the account exists. The count row keeps the user."""
        token_user = Agent(with_key=False)
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=10), token_user, project_id=project.id)
        _entry(
            db_session, project, "owner-gone", MIDWEEK, token_user,
            writer_kind=SIGNED_IN, writer_client=PACKAGE, owner_id=None,
        )
        # Who began it is read from the call, so what that user searched for before still counts.
        assert _this_week(db_session)["recall_before_research"] == {"starts": 1, "preceded_by_recall": 1, "share": 1.0}
        # A key's call is not a token's, whoever the owner was.
        _entry(
            db_session, project, "not-a-token", MIDWEEK + timedelta(hours=1),
            writer_kind=SIGNED_IN, writer_client=PACKAGE, owner_id=None, counted=False,
        )
        _event(
            db_session, "evidence_capture", MIDWEEK + timedelta(hours=1), Agent(),
            project_id=project.id, status_code=201, result_count=1, duration_ms=25,
        )

        assert _this_week(db_session)["research_starts"]["evidence_sessions"] == 1

    def test_a_session_is_a_start_only_when_the_call_that_began_it_was_counted(self, db_session, project):
        """Both figures divide by research starts. A start the count never saw would be set
        against recall calls it never saw either, and read as research begun without looking."""
        agent = Agent()
        _entry(db_session, project, "counted", MIDWEEK, agent)
        _entry(db_session, project, "row-not-written", MIDWEEK + timedelta(hours=1), agent, counted=False)

        assert _this_week(db_session)["research_starts"] == {"mission_submits": 0, "evidence_sessions": 1, "total": 1}

    def test_a_session_begun_under_the_benchmark_label_is_not_a_start(self, db_session, project):
        """A benchmark's submit is not a start, and neither is what a benchmark captures."""
        _entry(db_session, project, "benchmark-run", MIDWEEK, purpose=BENCHMARK)

        assert _this_week(db_session)["research_starts"]["evidence_sessions"] == 0

    def test_only_the_call_that_wrote_the_entry_makes_its_session_a_start(self, db_session, project, other_project):
        agent = Agent()
        _entry(db_session, project, "pricing", MIDWEEK, agent, counted=False)
        capture = {"project_id": project.id, "status_code": 201, "result_count": 1, "duration_ms": 40}

        def sessions() -> int:
            return _this_week(db_session)["research_starts"]["evidence_sessions"]

        # None of these is the call that wrote it: another key's, on another project, one
        # that failed, one that wrote nothing, a call of another kind, the worker's.
        _event(db_session, "evidence_capture", MIDWEEK, Agent(), **capture)
        _event(db_session, "evidence_capture", MIDWEEK, agent, **{**capture, "project_id": other_project.id})
        _event(db_session, "evidence_capture", MIDWEEK, agent, **{**capture, "status_code": 500})
        _event(db_session, "evidence_capture", MIDWEEK, agent, **{**capture, "result_count": 0})
        _event(db_session, "evidence_capture", MIDWEEK, agent, **{**capture, "result_count": None})
        _event(db_session, "session_note", MIDWEEK, agent, **capture)
        service = Agent(role=ROLE_SERVICE)
        service.key_id = agent.key_id
        _event(db_session, "evidence_capture", MIDWEEK, service, **capture)
        # Nor is one that had ended two minutes before, or one that arrived two minutes after.
        _event(db_session, "evidence_capture", MIDWEEK - timedelta(minutes=2), agent, **capture)
        _event(db_session, "evidence_capture", MIDWEEK + timedelta(minutes=2), agent, **capture)
        assert sessions() == 0

        _event(db_session, "evidence_capture", MIDWEEK - timedelta(milliseconds=30), agent, **capture)
        assert sessions() == 1

    def test_the_call_that_wrote_an_entry_is_one_under_way_when_it_was_written(self, db_session, project):
        agent = Agent()
        # A slow capture: it arrived ninety seconds before its entry was written, and was still going.
        _entry(db_session, project, "slow", MIDWEEK, agent, arrived=MIDWEEK - timedelta(seconds=90), took_ms=95_000)
        # This session's own row is missing. The same agent's capture five seconds earlier
        # had ended, so it is not the call that wrote it, though another caller's slow
        # capture, begun before that one, was still under way.
        later = MIDWEEK + timedelta(hours=2)
        _entry(db_session, project, "lost", later, agent, counted=False)
        capture = {"project_id": project.id, "status_code": 201, "result_count": 1}
        _event(db_session, "evidence_capture", later - timedelta(seconds=30), Agent(), duration_ms=60_000, **capture)
        _event(db_session, "evidence_capture", later - timedelta(seconds=5), agent, duration_ms=40, **capture)

        assert _this_week(db_session)["research_starts"]["evidence_sessions"] == 1

    def test_an_entry_may_seem_to_be_written_a_moment_after_its_call_ended(self, db_session, project):
        """The time a call took is kept in whole milliseconds, so its end is known only to
        the millisecond before. A second is allowed, and no more."""
        agent = Agent()
        within = timedelta(milliseconds=25, microseconds=600)
        _entry(db_session, project, "just-after", MIDWEEK, agent, arrived=MIDWEEK - within, took_ms=25)
        over = timedelta(seconds=1, milliseconds=26)
        later = MIDWEEK + timedelta(hours=1)
        _entry(db_session, project, "too-long-after", later, agent, arrived=later - over, took_ms=25)

        assert _this_week(db_session)["research_starts"]["evidence_sessions"] == 1

    def test_a_session_begins_when_its_capture_call_arrived(self, db_session, project):
        """A start is dated as a submitted mission is: at the arrival of the call that made it."""
        # The call arrived in the last second of one week and wrote its entry in the first of the next.
        _entry(
            db_session, project, "late-sunday", WEEK + timedelta(milliseconds=300),
            arrived=WEEK - timedelta(milliseconds=500), took_ms=1000,
        )
        # And one the other way round, at the end of the weeks asked for.
        next_week = WEEK + timedelta(days=7)
        _entry(
            db_session, project, "next-sunday", next_week + timedelta(milliseconds=300),
            arrived=next_week - timedelta(milliseconds=500), took_ms=1000,
        )

        review = _review(db_session, weeks=2)

        assert [week["research_starts"]["evidence_sessions"] for week in review["weeks"]] == [1, 1]

    def test_only_the_entries_sessions_began_with_are_read_however_many_they_hold(
        self, db_session, project, other_project,
    ):
        """The ledger only grows. Finding where sessions began must not read every entry into memory."""
        for number in range(40):
            _entry(db_session, project, "long", MIDWEEK + timedelta(minutes=number), counted=False)
        for _ in range(3):
            _entry(db_session, project, "tied", MIDWEEK, counted=False)
        _entry(db_session, other_project, "long", MIDWEEK + timedelta(minutes=7), counted=False)
        _entry(db_session, project, "began-earlier", MIDWEEK - timedelta(days=30), counted=False)
        _entry(db_session, project, "began-earlier", MIDWEEK, counted=False)
        _entry(db_session, project, "began-later", MIDWEEK + timedelta(days=2), counted=False)

        rows = _first_entries(db_session, MIDWEEK - timedelta(hours=1), MIDWEEK + timedelta(days=1))

        # One entry of the forty, and the three that were written at the same moment.
        assert sorted((row.project_id == project.id, row.session_key, row.created_at) for row in rows) == [
            (False, "long", MIDWEEK + timedelta(minutes=7)),
            (True, "long", MIDWEEK),
            (True, "tied", MIDWEEK),
            (True, "tied", MIDWEEK),
            (True, "tied", MIDWEEK),
        ]
        # Both ends of the period are in it.
        assert len(_first_entries(db_session, MIDWEEK, MIDWEEK)) == 4
        assert _first_entries(db_session, MIDWEEK + timedelta(microseconds=1), MIDWEEK + timedelta(minutes=6)) == []


# --------------------------------------------------------------------------- the two figures


RECALL_KINDS = ("ledger_search", "document_search", "ask")


@pytest.mark.usefixtures("counted_for_months")
class TestRecallBeforeResearch:
    def _figure(self, db) -> dict:
        return _this_week(db)["recall_before_research"]

    @pytest.mark.parametrize("kind", RECALL_KINDS)
    def test_a_recall_call_by_the_same_key_on_the_same_project_in_the_hour_before_counts(
        self, db_session, project, kind,
    ):
        agent = Agent()
        _event(db_session, kind, MIDWEEK - timedelta(minutes=20), agent, project_id=project.id, result_count=0)
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)

        assert self._figure(db_session) == {"starts": 1, "preceded_by_recall": 1, "share": 1.0}

    @pytest.mark.parametrize("kind", ["ledger_list", "ledger_entry", "document", "report", "document_chunks", OTHER])
    def test_reading_without_searching_is_not_recall(self, db_session, project, kind):
        agent = Agent()
        _event(db_session, kind, MIDWEEK - timedelta(minutes=20), agent, project_id=project.id)
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)

        assert self._figure(db_session) == {"starts": 1, "preceded_by_recall": 0, "share": 0.0}

    def test_an_evidence_session_is_preceded_the_same_way(self, db_session, project):
        agent = Agent()
        _event(db_session, "ledger_search", MIDWEEK - timedelta(minutes=5), agent, project_id=project.id, result_count=2)
        _entry(db_session, project, "pricing", MIDWEEK, agent)
        _entry(db_session, project, "suppliers", MIDWEEK + timedelta(hours=3), agent)

        assert self._figure(db_session) == {"starts": 2, "preceded_by_recall": 1, "share": 0.5}

    def test_the_hour_before_a_session_ends_when_its_capture_call_arrived(self, db_session, project):
        """A search made while the capture was under way came after the start, not before it."""
        agent = Agent()
        _event(db_session, "ledger_search", MIDWEEK + timedelta(seconds=1), agent, project_id=project.id, result_count=1)
        _entry(db_session, project, "pricing", MIDWEEK + timedelta(seconds=2), agent, arrived=MIDWEEK, took_ms=2500)

        assert self._figure(db_session) == {"starts": 1, "preceded_by_recall": 0, "share": 0.0}

    def test_each_start_is_judged_by_its_own_hour(self, db_session, project, other_project):
        """Several starts by one caller, and recall calls between them."""
        agent = Agent()
        at = MIDWEEK
        _event(db_session, "mission_submit", at, agent, project_id=project.id)
        _event(db_session, "ask", at + timedelta(minutes=30), agent, project_id=project.id)
        _event(db_session, "mission_submit", at + timedelta(minutes=45), agent, project_id=project.id)
        _event(db_session, "mission_submit", at + timedelta(minutes=45), agent, project_id=other_project.id)
        _event(db_session, "mission_submit", at + timedelta(minutes=90), agent, project_id=project.id)
        _event(db_session, "mission_submit", at + timedelta(minutes=91), agent, project_id=project.id)

        # The second is preceded, and the fourth, at the very end of the hour. Not the first,
        # not the one on another project, and not the fifth, a minute past the hour.
        assert self._figure(db_session) == {"starts": 5, "preceded_by_recall": 2, "share": 0.4}

    def test_the_recall_calls_are_read_a_few_at_a_time_and_not_all_at_once(self, db_session, project):
        """A caller can make any number of searches. The database is asked to hand them over
        as they are read, so that the review does not hold them all."""
        from sqlalchemy import event

        agent = Agent()
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=10), agent, project_id=project.id)
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)
        streamed: list[str] = []

        def seen(conn, cursor, statement, parameters, context, executemany):
            if context.execution_options.get("stream_results"):
                streamed.append(statement)

        bind = db_session.get_bind()
        event.listen(bind, "before_cursor_execute", seen)
        try:
            figure = self._figure(db_session)
        finally:
            event.remove(bind, "before_cursor_execute", seen)

        assert figure == {"starts": 1, "preceded_by_recall": 1, "share": 1.0}
        assert len(streamed) == 1
        assert "access_events" in streamed[0] and "kind IN" in streamed[0]

    def test_the_hour_is_sixty_minutes_and_ends_at_the_start(self, db_session, project):
        early, on_time, late = Agent(), Agent(), Agent()
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=61), early, project_id=project.id)
        _event(db_session, "mission_submit", MIDWEEK, early, project_id=project.id)
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=60), on_time, project_id=project.id)
        _event(db_session, "mission_submit", MIDWEEK, on_time, project_id=project.id)
        _event(db_session, "mission_submit", MIDWEEK, late, project_id=project.id)
        _event(db_session, "ask", MIDWEEK + timedelta(minutes=1), late, project_id=project.id)

        assert self._figure(db_session) == {"starts": 3, "preceded_by_recall": 1, "share": round(1 / 3, 4)}

    def test_a_recall_call_at_the_moment_of_the_start_is_not_before_it(self, db_session, project):
        agent = Agent()
        _event(db_session, "ledger_search", MIDWEEK, agent, project_id=project.id, result_count=3)
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)

        assert self._figure(db_session) == {"starts": 1, "preceded_by_recall": 0, "share": 0.0}

    def test_any_page_of_a_search_is_a_look_at_what_is_known(self, db_session, project):
        agent = Agent()
        _event(
            db_session, "ledger_search", MIDWEEK - timedelta(minutes=5), agent,
            project_id=project.id, result_count=4, page=2,
        )
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)

        assert self._figure(db_session) == {"starts": 1, "preceded_by_recall": 1, "share": 1.0}

    def test_another_keys_recall_does_not_count(self, db_session, project):
        searcher, submitter = Agent(), Agent()
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=10), searcher, project_id=project.id)
        _event(db_session, "mission_submit", MIDWEEK, submitter, project_id=project.id)

        assert self._figure(db_session)["preceded_by_recall"] == 0

    def test_two_keys_of_one_user_are_two_callers(self, db_session, project):
        first, second = Agent(), Agent()
        second.user_id = first.user_id
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=10), first, project_id=project.id)
        _event(db_session, "mission_submit", MIDWEEK, second, project_id=project.id)

        assert self._figure(db_session)["preceded_by_recall"] == 0

    def test_recall_on_another_project_does_not_count(self, db_session, project, other_project):
        agent = Agent()
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=10), agent, project_id=other_project.id)
        _event(db_session, "ledger_search", MIDWEEK - timedelta(minutes=10), agent, project_id=None)
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)

        assert self._figure(db_session)["preceded_by_recall"] == 0

    def test_a_document_search_across_every_project_counts_for_each(self, db_session, project):
        agent = Agent()
        _event(db_session, "document_search", MIDWEEK - timedelta(minutes=10), agent, project_id=None)
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)

        assert self._figure(db_session)["preceded_by_recall"] == 1

    def test_a_failed_recall_call_does_not_count(self, db_session, project):
        agent = Agent()
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=10), agent, project_id=project.id, status_code=500)
        _event(db_session, "ledger_search", MIDWEEK - timedelta(minutes=10), agent, project_id=project.id, status_code=422)
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)

        assert self._figure(db_session)["preceded_by_recall"] == 0

    def test_a_benchmarks_recall_call_does_not_count(self, db_session, project):
        agent = Agent()
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=10), agent, project_id=project.id, purpose=BENCHMARK)
        _event(db_session, "mission_submit", MIDWEEK, agent, project_id=project.id)

        assert self._figure(db_session)["preceded_by_recall"] == 0

    def test_a_package_with_a_signed_in_token_is_matched_by_its_user(self, db_session, project):
        same, other = Agent(with_key=False), Agent(with_key=False)
        _event(db_session, "ask", MIDWEEK - timedelta(minutes=10), same, project_id=project.id)
        _event(db_session, "mission_submit", MIDWEEK, same, project_id=project.id)
        _event(db_session, "mission_submit", MIDWEEK, other, project_id=project.id)
        # A key of the same user is a different caller from that user's token.
        keyed = Agent()
        keyed.user_id = same.user_id
        _event(db_session, "mission_submit", MIDWEEK, keyed, project_id=project.id)

        assert self._figure(db_session) == {"starts": 3, "preceded_by_recall": 1, "share": round(1 / 3, 4)}

    def test_a_session_begun_with_a_signed_in_token_is_matched_by_its_owner(self, db_session, project):
        person = _user(db_session, "token-user@example.com")
        caller = Agent(with_key=False)
        caller.user_id = person.id
        _event(db_session, "ledger_search", MIDWEEK - timedelta(minutes=5), caller, project_id=project.id)
        _entry(
            db_session, project, "token-session", MIDWEEK, caller,
            writer_kind=SIGNED_IN, writer_client=PACKAGE, owner_id=person.id,
        )
        # Another person's token, searching the same project, is not that caller.
        _entry(
            db_session, project, "someone-elses", MIDWEEK, Agent(with_key=False),
            writer_kind=SIGNED_IN, writer_client=PACKAGE, owner_id=_user(db_session, "another@example.com").id,
        )

        assert self._figure(db_session) == {"starts": 2, "preceded_by_recall": 1, "share": 0.5}

    def test_a_key_is_the_same_caller_whatever_is_known_of_its_owner(self, db_session, project):
        """A ledger entry keeps its owner only while the account exists; the key id is enough."""
        agent = Agent()
        _event(db_session, "ledger_search", MIDWEEK - timedelta(minutes=5), agent, project_id=project.id)
        _entry(db_session, project, "pricing", MIDWEEK, agent, owner_id=None)

        assert self._figure(db_session) == {"starts": 1, "preceded_by_recall": 1, "share": 1.0}

    def test_recall_late_in_one_week_counts_for_a_start_early_in_the_next(self, db_session, project):
        agent = Agent()
        _event(db_session, "ask", WEEK - timedelta(minutes=30), agent, project_id=project.id)
        _event(db_session, "mission_submit", WEEK + timedelta(minutes=10), agent, project_id=project.id)

        assert self._figure(db_session) == {"starts": 1, "preceded_by_recall": 1, "share": 1.0}

    def test_with_no_start_there_is_no_figure(self, db_session, project):
        _event(db_session, "ask", MIDWEEK, project_id=project.id)

        assert self._figure(db_session) == {"starts": 0, "preceded_by_recall": 0, "share": None}


@pytest.mark.usefixtures("counted_for_months")
class TestLedgerRecallPerResearchStart:
    def _figure(self, db) -> dict:
        return _this_week(db)["ledger_recall_per_research_start"]

    def test_it_is_ledger_searches_that_returned_something_over_research_starts(self, db_session, project):
        agent = Agent()
        for results in (3, 1, 12):
            _event(db_session, "ledger_search", MIDWEEK, agent, project_id=project.id, result_count=results)
        for offset in range(4):
            _event(db_session, "mission_submit", MIDWEEK + timedelta(hours=offset), agent, project_id=project.id)

        assert self._figure(db_session) == {
            "ledger_searches_with_results": 3, "research_starts": 4, "per_research_start": 0.75,
        }

    def test_a_search_read_in_several_pages_is_one_search(self, db_session, project):
        """Reading on through the pages of one search is not searching again."""
        agent = Agent()
        for page, results in ((1, 20), (2, 20), (3, 10)):
            _event(
                db_session, "ledger_search", MIDWEEK, agent, project_id=project.id, result_count=results, page=page,
            )
        _event(db_session, "mission_submit", MIDWEEK + timedelta(hours=1), agent, project_id=project.id)

        assert self._figure(db_session) == {
            "ledger_searches_with_results": 1, "research_starts": 1, "per_research_start": 1.0,
        }

    def test_a_search_that_found_nothing_is_not_counted(self, db_session, project):
        _event(db_session, "ledger_search", MIDWEEK, project_id=project.id, result_count=0)
        _event(db_session, "ledger_search", MIDWEEK, project_id=project.id, result_count=None)
        _event(db_session, "mission_submit", MIDWEEK, project_id=project.id)

        assert self._figure(db_session)["ledger_searches_with_results"] == 0
        assert self._figure(db_session)["per_research_start"] == 0.0

    def test_only_agents_successful_ledger_searches_are_counted(self, db_session, project):
        _event(db_session, "ledger_search", MIDWEEK, project_id=project.id, result_count=2)
        # None of these is one.
        _event(db_session, "ledger_search", MIDWEEK, project_id=project.id, result_count=2, status_code=500)
        _event(db_session, "ledger_search", MIDWEEK, project_id=project.id, result_count=2, purpose=BENCHMARK)
        _event(db_session, "ledger_search", MIDWEEK, Agent(role=ROLE_SERVICE), project_id=project.id, result_count=2)
        _event(db_session, "document_search", MIDWEEK, project_id=project.id, result_count=9)
        _event(db_session, "ask", MIDWEEK, project_id=project.id, result_count=4)
        _event(db_session, "ledger_list", MIDWEEK, project_id=project.id, result_count=20)
        _event(db_session, "ledger_search", WEEK - timedelta(hours=1), project_id=project.id, result_count=2)
        _event(db_session, "mission_submit", MIDWEEK, project_id=project.id)
        _entry(db_session, project, "pricing", MIDWEEK)

        assert self._figure(db_session) == {
            "ledger_searches_with_results": 1, "research_starts": 2, "per_research_start": 0.5,
        }

    def test_it_can_pass_one(self, db_session, project):
        for _ in range(5):
            _event(db_session, "ledger_search", MIDWEEK, project_id=project.id, result_count=1)
        _event(db_session, "mission_submit", MIDWEEK, project_id=project.id)

        assert self._figure(db_session)["per_research_start"] == 5.0

    def test_with_no_start_there_is_no_figure(self, db_session, project):
        _event(db_session, "ledger_search", MIDWEEK, project_id=project.id, result_count=2)

        assert self._figure(db_session) == {
            "ledger_searches_with_results": 1, "research_starts": 0, "per_research_start": None,
        }


# --------------------------------------------------------------------------- weeks counted only in part


class TestWeeksCountedOnlyInPart:
    """Counting began on a day, and rows go after 180. A week outside that is not a week of zeros."""

    def test_with_nothing_counted_no_week_is_counted_and_there_are_no_figures(self, db_session, project):
        _entry(db_session, project, "pricing", MIDWEEK, counted=False)

        week = _this_week(db_session)

        assert week["counted_from_start"] is False
        assert week["research_starts"] == {"mission_submits": 0, "evidence_sessions": 0, "total": 0}
        assert week["recall_before_research"] == {"starts": 0, "preceded_by_recall": 0, "share": None}
        assert week["ledger_recall_per_research_start"] == {
            "ledger_searches_with_results": 0, "research_starts": 0, "per_research_start": None,
        }

    def test_a_week_is_counted_from_its_start_when_counting_began_no_later_than_its_first_moment(self, db_session):
        _event(db_session, OTHER, WEEK)

        assert [week["counted_from_start"] for week in _review(db_session, weeks=2)["weeks"]] == [False, True]

    def test_the_week_counting_began_in_is_not_counted_from_its_start_and_the_next_one_is(self, db_session):
        _event(db_session, OTHER, WEEK + timedelta(microseconds=1))

        review = _review(db_session, weeks=3, now=NOW + timedelta(days=7))

        assert [(week["start"], week["counted_from_start"]) for week in review["weeks"]] == [
            ("2026-12-28", False),
            ("2027-01-04", False),
            ("2027-01-11", True),
        ]

    def test_asked_for_26_weeks_the_oldest_may_have_lost_rows_to_the_180_days(self, db_session):
        sunday = datetime(2027, 1, 10, 23, 0)
        _event(db_session, OTHER, sunday - timedelta(days=KEEP_DAYS))

        weeks = _review(db_session, weeks=26, now=sunday)["weeks"]

        assert [week["counted_from_start"] for week in weeks] == [False] + [True] * 25

    def test_a_week_in_which_rows_were_lost_has_fewer_starts_and_not_a_lower_figure(self, db_session, project):
        """The flag cannot see a gap in the middle. So nothing may be counted as a start
        unless the count itself holds it: then a gap takes from both sides of each figure."""
        _event(db_session, OTHER, COUNTING_BEGAN, Agent(role=ROLE_SERVICE, client="python-httpx/0.28.1"))
        agent = Agent()
        # The agent captured, searched and found, then began a second session. No row was written.
        _entry(db_session, project, "first", MIDWEEK, agent, counted=False)
        _entry(db_session, project, "second", MIDWEEK + timedelta(minutes=10), agent, counted=False)

        week = _this_week(db_session)

        assert week["counted_from_start"] is True
        assert week["research_starts"] == {"mission_submits": 0, "evidence_sessions": 0, "total": 0}
        assert week["recall_before_research"] == {"starts": 0, "preceded_by_recall": 0, "share": None}
        assert week["ledger_recall_per_research_start"] == {
            "ledger_searches_with_results": 0, "research_starts": 0, "per_research_start": None,
        }

    def test_what_the_ledger_holds_from_before_counting_began_is_not_a_start(self, db_session, project):
        """The ledger is older than the count. A session from before it has no searches to be set against."""
        began = MIDWEEK
        _entry(db_session, project, "before", began - timedelta(hours=3), counted=False)
        _event(db_session, OTHER, began)
        _entry(db_session, project, "at-that-moment", began)
        _entry(db_session, project, "after", began + timedelta(hours=2))

        week = _this_week(db_session)

        assert week["counted_from_start"] is False
        assert week["research_starts"] == {"mission_submits": 0, "evidence_sessions": 2, "total": 2}

    def test_a_start_in_the_first_hour_of_counting_is_left_out_of_the_share(self, db_session, project):
        """The hour before it was not all counted, so nobody can say whether recall came first."""
        began = MIDWEEK
        agent = Agent()
        _event(db_session, OTHER, began)
        _event(db_session, "mission_submit", began + timedelta(minutes=59, seconds=59), agent, project_id=project.id)
        _event(db_session, "mission_submit", began + timedelta(minutes=60), agent, project_id=project.id)

        week = _this_week(db_session)

        assert week["research_starts"]["total"] == 2
        assert week["recall_before_research"] == {"starts": 1, "preceded_by_recall": 0, "share": 0.0}
        assert week["ledger_recall_per_research_start"]["research_starts"] == 2


# --------------------------------------------------------------------------- the route


ROUTE = f"{API}/admin/stats/usage-review"


class TestTheRoute:
    @pytest.mark.parametrize("role", [ROLE_ADMIN, ROLE_OWNER])
    def test_an_administrator_is_given_the_review(self, client, db_session, role):
        admin = _user(db_session, "admin@example.com", role=role)

        response = client.get(ROUTE, headers=_token(admin))

        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"
        body = response.json()
        assert set(body) == {
            "generated_at", "counted_since", "kept_days", "query_text_stored", "table_rows", "weeks",
        }
        assert len(body["weeks"]) == 4
        assert set(body["weeks"][0]) == {
            "start", "end", "complete", "counted_from_start", "agents", "service_account", "benchmark", "rows",
            "mission_waits", "tokens", "research_starts", "recall_before_research",
            "ledger_recall_per_research_start",
        }
        assert set(body["weeks"][0]["agents"]) == {"calls", "succeeded", "by_kind", "by_client", "other_clients"}

    def test_an_empty_review_is_small(self, client, db_session):
        """An agent reads this answer. Four weeks of nothing must not be pages of zeros."""
        admin = _user(db_session, "admin@example.com", role=ROLE_ADMIN)

        response = client.get(ROUTE, headers=_token(admin))

        assert len(response.text) < 5000

    @pytest.mark.parametrize("role", [ROLE_MEMBER, ROLE_VIEWER])
    def test_anyone_who_is_not_an_administrator_is_refused(self, client, db_session, role):
        person = _user(db_session, "person@example.com", role=role)
        key_headers, _ = _key(db_session, person)

        for headers in (_token(person), key_headers):
            response = client.get(ROUTE, headers=headers)
            assert response.status_code == 403
            assert "weeks" not in response.text

    def test_a_member_is_refused_with_permissions_switched_off_too(self, client, db_session, monkeypatch):
        monkeypatch.setattr(settings, "rbac_enabled", False)
        person = _user(db_session, "person@example.com")

        assert client.get(ROUTE, headers=_token(person)).status_code == 403

    def test_the_service_account_is_refused(self, client, db_session):
        worker = _user(db_session, "worker@example.com", role=ROLE_SERVICE)
        headers, _ = _key(db_session, worker, client_name="python-httpx/0.28.1")

        assert client.get(ROUTE, headers=headers).status_code == 403

    def test_nobody_is_refused(self, client, db_session):
        assert client.get(ROUTE).status_code == 401
        assert client.get(ROUTE, headers={"X-API-Key": "tl_not-a-key"}).status_code == 401

    def test_the_number_of_weeks_and_the_first_day_can_be_asked_for(self, client, db_session):
        admin = _user(db_session, "admin@example.com", role=ROLE_ADMIN)
        headers = _token(admin)

        one = client.get(ROUTE, headers=headers, params={"weeks": 1})
        from_a_day = client.get(ROUTE, headers=headers, params={"weeks": 26, "start": "2026-01-03"})

        assert len(one.json()["weeks"]) == 1
        assert [week["start"] for week in from_a_day.json()["weeks"]][:2] == ["2026-01-03", "2026-01-10"]
        assert len(from_a_day.json()["weeks"]) == 26

    @pytest.mark.parametrize(
        "params",
        [
            {"weeks": 0}, {"weeks": 27}, {"weeks": "many"}, {"start": "last-week"},
            {"start": "0001-01-01"}, {"start": "2019-12-31"},
        ],
    )
    def test_an_answer_that_makes_no_sense_is_not_asked_for(self, client, db_session, params):
        admin = _user(db_session, "admin@example.com", role=ROLE_ADMIN)

        assert client.get(ROUTE, headers=_token(admin), params=params).status_code == 422

    def test_a_first_day_far_in_the_future_is_answered_with_no_weeks(self, client, db_session):
        admin = _user(db_session, "admin@example.com", role=ROLE_ADMIN)

        response = client.get(ROUTE, headers=_token(admin), params={"start": "9999-12-31", "weeks": 26})

        assert response.status_code == 200
        assert response.json()["weeks"] == []

    @pytest.mark.usefixtures("counted_for_months")
    def test_calls_made_through_the_api_are_in_the_review(self, client, db_session):
        admin = _user(db_session, "admin@example.com", role=ROLE_ADMIN)
        agent_headers, _ = _key(db_session, admin)
        project = _project(db_session, admin)
        params = {"project_id": str(project.id)}

        captured = client.post(
            f"{API}/evidence/capture",
            headers=agent_headers,
            json={
                "project_id": str(project.id),
                "session_key": "copper",
                "entries": [
                    {"claim": "Copper prices rose in March", "source_url": "https://example.com/a", "disposition": "supporting"},
                ],
            },
        )
        assert captured.status_code == 201, captured.text
        assert client.get(f"{API}/evidence/search", headers=agent_headers, params={**params, "q": "copper"}).status_code == 200
        assert client.get(f"{API}/evidence/search", headers=agent_headers, params={**params, "q": "zinc"}).status_code == 200
        assert client.get(f"{API}/evidence", headers=agent_headers, params=params).status_code == 200
        # The web app's own calls are not an agent's.
        assert client.get(f"{API}/evidence", headers=_token(admin), params=params).status_code == 200

        week = client.get(ROUTE, headers=_token(admin), params={"weeks": 1}).json()["weeks"][0]

        assert week["counted_from_start"] is True
        assert week["agents"]["calls"] == 4
        assert week["agents"]["by_kind"] == {"evidence_capture": 1, "ledger_search": 2, "ledger_list": 1}
        assert week["agents"]["by_client"] == [{"client": PACKAGE, "calls": 4}]
        assert week["rows"]["writing"] == 1 and week["rows"]["reading_the_ledger"] == 3
        assert week["research_starts"] == {"mission_submits": 0, "evidence_sessions": 1, "total": 1}
        assert week["ledger_recall_per_research_start"] == {
            "ledger_searches_with_results": 1, "research_starts": 1, "per_research_start": 1.0,
        }
        # The searches came after the session began, so they did not precede it.
        assert week["recall_before_research"] == {"starts": 1, "preceded_by_recall": 0, "share": 0.0}

    def test_the_review_given_to_a_key_is_itself_counted_as_a_call(self, client, db_session):
        admin = _user(db_session, "admin@example.com", role=ROLE_ADMIN)
        headers, _ = _key(db_session, admin)

        assert client.get(ROUTE, headers=headers, params={"weeks": 1}).status_code == 200
        week = client.get(ROUTE, headers=headers, params={"weeks": 1}).json()["weeks"][0]

        assert week["agents"]["by_kind"][OTHER] == 1

    def test_the_totals_the_observability_page_polls_are_as_they_were(self):
        """The review is an answer of its own, so the page's 30-second poll carries none of it."""
        from app.schemas.admin_stats import AdminStatsResponse

        assert not {"weeks", "usage_review", "agents", "rows"} & set(AdminStatsResponse.model_fields)
