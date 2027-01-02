"""Migration 061_access_events and the usage review, against a real PostgreSQL.

The unit suite runs on SQLite. What is proved here is what SQLite cannot show: that the
migration alone makes the table the model declares, that a count holds no foreign key, and
that the review's grouped queries run on PostgreSQL and give the same numbers.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import sessionmaker

from alembic import command

pytestmark = pytest.mark.integration

REV_060 = "060_row_writers"
PACKAGE = "tracelab-mcp/2.2.2 (darwin)"
_HASH = "placeholder-not-a-real-hash"

# A Wednesday. Its week runs from Monday 2027-01-04 to Monday 2027-01-11.
NOW = datetime(2027, 1, 6, 15, 30)
MIDWEEK = datetime(2027, 1, 5, 12, 0)
# A Sunday, a month before: the week it falls in was counted only in part.
COUNTING_BEGAN = datetime(2026, 12, 6, 12, 0)

EXPECTED_COLUMNS = {
    "id": ("UUID", False),
    "occurred_at": ("TIMESTAMP", False),
    "kind": ("VARCHAR(32)", False),
    "handler": ("VARCHAR(100)", True),
    "method": ("VARCHAR(8)", False),
    "status_code": ("INTEGER", False),
    "duration_ms": ("INTEGER", True),
    "signed_in_by": ("VARCHAR(16)", False),
    "key_id": ("UUID", True),
    "user_id": ("UUID", False),
    "role": ("VARCHAR(50)", False),
    "client": ("VARCHAR(200)", True),
    "tool_call": ("VARCHAR(64)", True),
    "project_id": ("UUID", True),
    "mission_id": ("UUID", True),
    "result_count": ("INTEGER", True),
    "page": ("INTEGER", True),
    "purpose": ("VARCHAR(32)", True),
    "query_length": ("INTEGER", True),
    "query_text": ("TEXT", True),
}


@pytest.fixture
def migrated(alembic_cfg, migration_db_url):
    engine = create_engine(migration_db_url)
    try:
        command.upgrade(alembic_cfg, "head")
        yield engine
    finally:
        engine.dispose()


class TestTheMigration:
    def test_upgrade_makes_the_table_and_downgrade_removes_it(self, alembic_cfg, migration_db_url):
        engine = create_engine(migration_db_url)
        try:
            command.upgrade(alembic_cfg, "head")
            columns = {column["name"]: column for column in inspect(engine).get_columns("access_events")}
            assert {
                name: (str(column["type"]), column["nullable"]) for name, column in columns.items()
            } == EXPECTED_COLUMNS
            assert inspect(engine).get_pk_constraint("access_events")["constrained_columns"] == ["id"]
            assert inspect(engine).get_foreign_keys("access_events") == []
            assert {
                index["name"]: index["column_names"] for index in inspect(engine).get_indexes("access_events")
            } == {"ix_access_events_occurred_at": ["occurred_at"]}

            command.downgrade(alembic_cfg, REV_060)
            assert "access_events" not in inspect(engine).get_table_names()
            # The tables the step before it made are untouched.
            assert "writer_kind" in {column["name"] for column in inspect(engine).get_columns("missions")}

            command.upgrade(alembic_cfg, "head")
            assert "access_events" in inspect(engine).get_table_names()
        finally:
            engine.dispose()

    def test_the_table_is_the_one_the_model_declares(self, migrated):
        from app.models.access_event import AccessEvent

        declared = {
            column.name: (str(column.type.compile(dialect=migrated.dialect)), column.nullable)
            for column in AccessEvent.__table__.columns
        }
        made = {
            column["name"]: (str(column["type"]), column["nullable"])
            for column in inspect(migrated).get_columns("access_events")
        }
        normalise = lambda kind: kind.replace("TIMESTAMP WITHOUT TIME ZONE", "TIMESTAMP")  # noqa: E731
        assert {name: (normalise(kind), nullable) for name, (kind, nullable) in declared.items()} == made
        assert list(made) == list(declared), "the columns are in the model's order"


def _values(kind: str, at: datetime, **extra) -> dict:
    values = {
        "occurred_at": at,
        "kind": kind,
        "method": "GET",
        "status_code": 200,
        "signed_in_by": "key",
        "user_id": uuid4(),
        "role": "member",
        "client": PACKAGE,
        # As the routes leave it: a ledger search or list always says which page it was.
        "page": 1 if kind in ("ledger_search", "ledger_list") else None,
    }
    values.update(extra)
    return values


class TestCountsOnPostgresql:
    def test_a_count_is_written_as_the_middleware_writes_it(self, migrated, monkeypatch):
        from app.core import access_events
        from app.models.access_event import AccessEvent

        monkeypatch.setattr(access_events, "SessionLocal", sessionmaker(bind=migrated))
        key_id, user_id, project_id, mission_id = uuid4(), uuid4(), uuid4(), uuid4()

        access_events._write(
            _values(
                "ledger_search", MIDWEEK, handler="evidence.search_evidence", key_id=key_id, user_id=user_id,
                project_id=project_id, mission_id=mission_id, tool_call=str(uuid4()), result_count=3, page=2,
                purpose="benchmark", query_length=13, query_text=None,
            )
        )

        with sessionmaker(bind=migrated)() as db:
            row = db.query(AccessEvent).one()
            # Ids that name no row anywhere: the count holds no foreign key.
            assert (row.key_id, row.user_id, row.project_id, row.mission_id) == (key_id, user_id, project_id, mission_id)
            assert (row.kind, row.result_count, row.page, row.purpose, row.query_length, row.query_text) == (
                "ledger_search", 3, 2, "benchmark", 13, None,
            )

    @pytest.mark.parametrize("missing", ["signed_in_by", "user_id", "role"])
    def test_a_row_without_its_caller_is_refused(self, migrated, monkeypatch, missing):
        """A call with nobody signed in is not counted. The table would not take one either."""
        from app.core import access_events
        from app.models.access_event import AccessEvent

        monkeypatch.setattr(access_events, "SessionLocal", sessionmaker(bind=migrated))

        with pytest.raises(IntegrityError):
            access_events._write(_values("other", MIDWEEK, **{missing: None}))

        with sessionmaker(bind=migrated)() as db:
            assert db.query(AccessEvent).count() == 0

    def test_a_role_as_long_as_the_users_table_allows_is_stored(self, migrated, monkeypatch):
        from app.core import access_events
        from app.models.access_event import AccessEvent

        monkeypatch.setattr(access_events, "SessionLocal", sessionmaker(bind=migrated))

        access_events._write(_values("other", MIDWEEK, role="r" * 50))

        with sessionmaker(bind=migrated)() as db:
            assert db.query(AccessEvent).one().role == "r" * 50

    def test_what_a_caller_chose_is_stored_in_a_form_postgresql_takes(self, migrated, monkeypatch):
        """SQLite takes any whole number and any character. PostgreSQL refuses a page number
        past its integer and a NUL in text, and a refused row is a call that is not counted."""
        from app.core import access_events
        from app.core.config import settings
        from app.core.security import AuthenticatedUser
        from app.models.access_event import AccessEvent

        monkeypatch.setattr(access_events, "SessionLocal", sessionmaker(bind=migrated))
        monkeypatch.setattr(settings, "access_events_store_query", True)
        caller = AuthenticatedUser(
            user_id=uuid4(), email="agent@example.com", display_name="agent", role="member", api_key_id=uuid4(),
        )
        scope = {
            "type": "http", "method": "GET", "path": "/", "query_string": b"",
            "headers": [(b"user-agent", (PACKAGE + " and a sentence the caller added").encode())],
        }
        notes = access_events._Notes(caller=caller, page=3_000_000_000, query=" copper\x00 tariffs ", results=0)

        access_events._write(access_events._row_for(scope, notes, 200, MIDWEEK, 5))

        with sessionmaker(bind=migrated)() as db:
            row = db.query(AccessEvent).one()
            assert (row.page, row.query_text, row.query_length) == (2_147_483_647, "copper tariffs", 14)
            assert row.client == PACKAGE

        # What the table does with such values as they were sent.
        with pytest.raises(DataError):
            access_events._write(_values("ledger_search", MIDWEEK, page=3_000_000_000))
        with pytest.raises(Exception, match="NUL"):
            access_events._write(_values("ledger_search", MIDWEEK, query_text="copper\x00 tariffs"))

    def test_the_database_names_the_ten_busiest_clients_and_adds_up_the_rest(self, migrated):
        from app.models.access_event import AccessEvent
        from app.services.usage_review import usage_review

        with sessionmaker(bind=migrated)() as db:
            for number in range(12):
                name = f"agent-{11 - number:02d}/1.0"
                db.add(AccessEvent(**_values("other", MIDWEEK, key_id=uuid4(), client=name)))
                db.add(AccessEvent(**_values("ask", MIDWEEK, key_id=uuid4(), client=name, purpose="benchmark")))
            for _ in range(3):
                db.add(AccessEvent(**_values("other", MIDWEEK, key_id=uuid4(), client=None)))
            db.commit()

            week = usage_review(db, weeks=1, now=NOW).model_dump(mode="json")["weeks"][0]

        # The busiest first; those with as many calls by name. Three names are not named.
        assert week["agents"]["by_client"] == [{"client": None, "calls": 3}] + [
            {"client": f"agent-{number:02d}/1.0", "calls": 1} for number in range(9)
        ]
        assert week["agents"]["other_clients"] == {"names": 3, "calls": 3}
        assert [entry["client"] for entry in week["benchmark"]["by_client"]] == [
            f"agent-{number:02d}/1.0" for number in range(10)
        ]
        assert week["benchmark"]["other_clients"] == {"names": 2, "calls": 2}
        assert week["service_account"] == {
            "calls": 0, "succeeded": 0, "by_kind": {}, "by_client": [], "other_clients": {"names": 0, "calls": 0},
        }

    def test_rows_past_their_180_days_are_removed(self, migrated):
        from app.core.access_events import prune
        from app.models.access_event import AccessEvent

        with sessionmaker(bind=migrated)() as db:
            now = datetime.utcnow()
            db.add_all(
                AccessEvent(**_values("other", now - age))
                for age in (timedelta(days=181), timedelta(days=400), timedelta(days=179), timedelta(minutes=1))
            )
            db.commit()

            assert prune(db) == 2
            assert db.query(AccessEvent).count() == 2

    def test_the_review_gives_the_same_numbers_as_on_sqlite(self, migrated):
        from app.models.access_event import AccessEvent
        from app.models.evidence_ledger import LedgerEntry, LedgerSource
        from app.models.project import Project
        from app.models.usage_record import UsageRecord
        from app.models.user import User
        from app.models.workspace import Workspace
        from app.services.usage_review import usage_review

        with sessionmaker(bind=migrated)() as db:
            owner = User(email="owner@example.com", display_name="owner", password_hash=_HASH, role="member")
            db.add(owner)
            db.flush()
            space = Workspace(name="Review space")
            db.add(space)
            db.flush()
            project = Project(name="Review project", workspace_id=space.id, owner_id=owner.id)
            db.add(project)
            db.flush()

            agent_key, other_key, worker_key = uuid4(), uuid4(), uuid4()
            waited = uuid4()

            def event(kind: str, at: datetime, key=agent_key, **extra) -> None:
                db.add(AccessEvent(**_values(kind, at, key_id=key, user_id=owner.id, **extra)))

            # Counting began a month ago, with a call of the worker's.
            event("other", COUNTING_BEGAN, key=worker_key, role="service", client="python-httpx/0.28.1")
            # An agent looks, then starts: a search that found something, read on to its second
            # page, then a submitted mission.
            event("ledger_search", MIDWEEK - timedelta(minutes=30), project_id=project.id, result_count=4)
            event("ledger_search", MIDWEEK - timedelta(minutes=29), project_id=project.id, result_count=4, page=2)
            event("mission_submit", MIDWEEK, project_id=project.id)
            # Another key starts without looking.
            event("mission_create_submit", MIDWEEK, key=other_key, project_id=project.id, status_code=201)
            # Searches that count for nothing: found nothing, failed, a benchmark's.
            event("ledger_search", MIDWEEK, project_id=project.id, result_count=0)
            event("ledger_search", MIDWEEK, project_id=project.id, result_count=2, status_code=500)
            event("ledger_search", MIDWEEK, project_id=project.id, result_count=2, purpose="benchmark")
            # One mission waited on: one tool call of three requests, and one request that named none.
            for _ in range(3):
                event("mission_status", MIDWEEK, mission_id=waited, tool_call="call-a")
            event("mission_status", MIDWEEK, mission_id=waited)
            # The worker, and a call that was refused.
            event("other", MIDWEEK, key=worker_key, role="service", client="python-httpx/0.28.1")
            event("other", MIDWEEK, status_code=403)
            # Last week's call is not in this week.
            event("ask", MIDWEEK - timedelta(days=7), project_id=project.id)

            def capture(at: datetime, **extra) -> None:
                values = {"project_id": project.id, "status_code": 201, "result_count": 1, "duration_ms": 25}
                values.update(extra)
                event("evidence_capture", at, method="POST", **values)

            def entry(session_key: str, at: datetime, *, origin="mcp-agent", key=agent_key, named=PACKAGE) -> None:
                source = LedgerSource(
                    project_id=project.id, source_url=f"https://example.com/{uuid4().hex}",
                    source_url_hash=uuid4().hex + uuid4().hex, first_seen_at=at, last_seen_at=at, sighting_count=1,
                )
                db.add(source)
                db.flush()
                db.add(
                    LedgerEntry(
                        project_id=project.id, session_key=session_key, origin=origin, claim="A claim",
                        source_url=source.source_url, source_id=source.id, disposition="supporting",
                        created_at=at, updated_at=at, writer_kind="key", writer_key_id=key,
                        writer_client=named, owner_id=owner.id,
                    )
                )

            # A session from the day before counting began: the ledger holds it, the count
            # does not, and it is not a start. One begun two hours into counting is.
            entry("before-the-count", COUNTING_BEGAN - timedelta(days=1))
            entry("first-counted", COUNTING_BEGAN + timedelta(hours=2))
            capture(COUNTING_BEGAN + timedelta(hours=2))
            # Last week's session, which the agent adds to this week.
            entry("old-session", MIDWEEK - timedelta(days=7))
            capture(MIDWEEK - timedelta(days=7))
            entry("old-session", MIDWEEK + timedelta(hours=3))
            capture(MIDWEEK + timedelta(hours=3))
            # This week's new session begins two hours after the agent's last search, so
            # nothing precedes it. Its call arrived 400 ms before it wrote two entries at one
            # instant, and the agent adds a third half an hour later.
            began = MIDWEEK + timedelta(hours=2)
            capture(began - timedelta(milliseconds=400), duration_ms=900, result_count=2)
            entry("new-session", began)
            entry("new-session", began)
            entry("new-session", began + timedelta(minutes=30))
            capture(began + timedelta(minutes=30))
            # Two sessions that are not starts: one whose call's row could not be written, and
            # one begun under the benchmark label.
            entry("row-lost", MIDWEEK + timedelta(hours=4))
            entry("benchmark-session", MIDWEEK + timedelta(hours=5))
            capture(MIDWEEK + timedelta(hours=5), purpose="benchmark")
            # What the worker delivered for the submitted mission is written with a key too,
            # the service account's, and is not a second start.
            entry(
                f"deepsearch:{uuid4()}", MIDWEEK + timedelta(minutes=20),
                origin="deepsearch-worker", key=worker_key, named="python-httpx/0.28.1",
            )
            for tokens in (1_000, None, 250):
                db.add(
                    UsageRecord(
                        kind="search_ask", status="completed", attribution="user", total_tokens=tokens,
                        recorded_at=MIDWEEK, updated_at=MIDWEEK,
                    )
                )
            db.commit()

            review = usage_review(db, weeks=6, now=NOW).model_dump(mode="json")

        weeks = review["weeks"]
        assert review["counted_since"] == COUNTING_BEGAN.isoformat()
        assert [(row["row"], row["kinds"]) for row in review["table_rows"]][:1] == [("waiting", ["mission_status"])]
        assert len(review["table_rows"]) == 7
        assert [(week["start"], week["counted_from_start"]) for week in weeks] == [
            ("2026-11-30", False), ("2026-12-07", True), ("2026-12-14", True), ("2026-12-21", True),
            ("2026-12-28", True), ("2027-01-04", True),
        ]
        # The week counting began in: the worker's first call, and the one session begun after it.
        first_week = weeks[0]
        assert (first_week["service_account"]["calls"], first_week["agents"]["calls"]) == (1, 1)
        assert first_week["research_starts"] == {"mission_submits": 0, "evidence_sessions": 1, "total": 1}
        assert first_week["recall_before_research"] == {"starts": 1, "preceded_by_recall": 0, "share": 0.0}

        last_week, week = weeks[-2], weeks[-1]
        assert (last_week["start"], week["start"], week["complete"]) == ("2026-12-28", "2027-01-04", False)
        assert last_week["agents"]["calls"] == 2
        assert last_week["research_starts"] == {"mission_submits": 0, "evidence_sessions": 1, "total": 1}

        assert (week["agents"]["calls"], week["agents"]["succeeded"]) == (14, 12)
        assert list(week["agents"]["by_kind"].items()) == [
            ("mission_status", 4), ("evidence_capture", 3), ("mission_create_submit", 1), ("mission_submit", 1),
            ("ledger_search", 4), ("other", 1),
        ]
        assert week["agents"]["by_client"] == [{"client": PACKAGE, "calls": 14}]
        assert week["agents"]["other_clients"] == {"names": 0, "calls": 0}
        assert week["service_account"]["calls"] == 1
        assert week["service_account"]["by_client"] == [{"client": "python-httpx/0.28.1", "calls": 1}]
        assert week["benchmark"]["by_kind"] == {"evidence_capture": 1, "ledger_search": 1}
        assert week["rows"] == {
            "waiting": 4, "writing": 4, "reading_documents_and_reports": 0, "reading_the_ledger": 4,
            "searching_and_asking": 4, "everything_else": 2, "little_used": 0,
        }
        assert week["mission_waits"] == {
            "missions": 1, "status_requests": 4, "tool_calls": 2, "tool_calls_per_mission": 2.0,
        }
        assert week["tokens"] == [{"kind": "search_ask", "records": 3, "total_tokens": 1_250}]
        # Of the five sessions the ledger shows beginning this week, one is a start.
        assert week["research_starts"] == {"mission_submits": 2, "evidence_sessions": 1, "total": 3}
        assert week["recall_before_research"] == {"starts": 3, "preceded_by_recall": 1, "share": round(1 / 3, 4)}
        # The search read on to its second page is one search.
        assert week["ledger_recall_per_research_start"] == {
            "ledger_searches_with_results": 1, "research_starts": 3, "per_research_start": round(1 / 3, 4),
        }
