"""Calls made by agents are counted, one small row each.

A call gets a row when it was made with a valid API key, or when it named itself as the
MCP package. The web app's own page loads get none. The row says what kind of call it was,
who made it, whether it succeeded and how many results it returned. It never holds what
was searched for, only how long the text was, unless storing is switched on.

Counting must never cost the caller anything: a row that cannot be written is logged as
an error and the answer goes out unchanged.
"""

from __future__ import annotations

import importlib
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.core import access_events
from app.core.access_events import (
    BENCHMARK,
    KEEP_DAYS,
    KIND_OF_HANDLER,
    KIND_OF_MODULE,
    KINDS,
    OTHER,
    handler_name,
    is_counted,
    kind_of,
    prune,
)
from app.core.attribution import CLIENT_MAX_LENGTH, KEY, SIGNED_IN
from app.core.config import settings
from app.core.database import Base, engine
from app.core.security import (
    ROLE_ADMIN,
    ROLE_MEMBER,
    ROLE_SERVICE,
    AuthenticatedUser,
    create_access_token,
    generate_api_key,
    get_key_prefix,
    hash_api_key,
)
from app.main import app
from app.models.access_event import AccessEvent
from app.models.api_key import APIKey
from app.models.evidence_ledger import LedgerEntry
from app.models.mission import Mission
from app.models.project import Project
from app.models.space_member import SpaceMember
from app.models.user import User
from app.models.workspace import Workspace

API = settings.api_v1_prefix
PACKAGE = "tracelab-mcp/2.2.2 (darwin)"
OLDER_PACKAGE = "node"
BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15"
_HASH = "placeholder-not-a-real-hash"


class _Recorder:
    """Stands in for the module's logger. Alembic switches existing loggers off when it
    runs in the same process, so what was logged is read from here and not from caplog."""

    def __init__(self):
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.tracebacks: list[bool] = []

    def error(self, message, *args, **kwargs):
        self.errors.append(message % args if args else message)
        self.tracebacks.append(bool(kwargs.get("exc_info")))

    def warning(self, message, *args, **kwargs):
        self.warnings.append(message % args if args else message)

    def info(self, *args, **kwargs):
        pass

    exception = info


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _a_fresh_budget_for_calls_with_nobody_signed_in(monkeypatch):
    monkeypatch.setattr(access_events, "_anonymous", access_events._AnonymousBudget())


def _user(db, email: str, role: str = ROLE_MEMBER) -> User:
    user = User(email=email, display_name=email.split("@")[0], password_hash=_HASH, role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _token(user: User, client_name: str | None = BROWSER) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}
    if client_name is not None:
        headers["User-Agent"] = client_name
    return headers


def _key(db, user: User, *, client_name: str | None = PACKAGE):
    """A key for the user: the headers that use it, and its row."""
    plain = generate_api_key()
    row = APIKey(user_id=user.id, name="Research agent", key_hash=hash_api_key(plain), key_prefix=get_key_prefix(plain))
    db.add(row)
    db.commit()
    db.refresh(row)
    headers = {"X-API-Key": plain}
    if client_name is not None:
        headers["User-Agent"] = client_name
    return headers, row


def _project(db, member: User, *, name: str = "Counting project") -> Project:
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


def _mission(db, project: Project, owner: User, status: str = "draft") -> Mission:
    row = Mission(
        mission_id=f"READS-{uuid4().hex[:8]}",
        title="Counting check",
        objective="Find out which calls are counted.",
        success_criteria=["Each call has one row"],
        status=status,
        project_id=project.id,
        owner_id=owner.id,
        workspace_id=project.workspace_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _rows(db) -> list[AccessEvent]:
    db.expire_all()
    return db.query(AccessEvent).order_by(AccessEvent.occurred_at, AccessEvent.id).all()


def _only(db) -> AccessEvent:
    rows = _rows(db)
    assert len(rows) == 1, [(row.kind, row.handler, row.status_code) for row in rows]
    return rows[0]


def _capture(client, headers, project: Project, session_key: str, claims: list[str]):
    return client.post(
        f"{API}/evidence/capture",
        headers=headers,
        json={
            "project_id": str(project.id),
            "session_key": session_key,
            "entries": [
                {"claim": claim, "source_url": f"https://example.com/{index}", "disposition": "supporting"}
                for index, claim in enumerate(claims)
            ],
        },
    )


# --------------------------------------------------------------------------- which calls


class TestWhichCallsAreCounted:
    def test_a_call_made_with_a_valid_key_is_counted_once(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, key = _key(db_session, user)
        before = datetime.utcnow()

        assert client.get(f"{API}/projects", headers=headers).status_code == 200

        row = _only(db_session)
        assert row.signed_in_by == KEY
        assert row.key_id == key.id
        assert row.user_id == user.id
        assert row.role == ROLE_MEMBER
        assert row.client == PACKAGE
        assert row.method == "GET"
        assert row.status_code == 200
        assert before - timedelta(seconds=1) <= row.occurred_at <= datetime.utcnow() + timedelta(seconds=1)

    def test_a_key_is_counted_whatever_the_client_calls_itself(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        for name in (OLDER_PACKAGE, "python-httpx/0.28.1", BROWSER, None):
            headers, _ = _key(db_session, user, client_name=name)
            if name is None:
                headers["User-Agent"] = ""
            assert client.get(f"{API}/projects", headers=headers).status_code == 200

        assert [row.client for row in _rows(db_session)] == [OLDER_PACKAGE, "python-httpx/0.28.1", BROWSER, None]

    def test_the_web_apps_own_calls_are_not_counted(self, client, db_session):
        user = _user(db_session, "person@example.com")

        assert client.get(f"{API}/projects", headers=_token(user)).status_code == 200
        assert client.get(f"{API}/projects", headers=_token(user, client_name=None)).status_code == 200

        assert _rows(db_session) == []

    def test_a_package_set_up_with_a_signed_in_token_is_counted(self, client, db_session):
        user = _user(db_session, "person@example.com")

        assert client.get(f"{API}/projects", headers=_token(user, PACKAGE)).status_code == 200

        row = _only(db_session)
        assert (row.signed_in_by, row.key_id, row.user_id, row.client) == (SIGNED_IN, None, user.id, PACKAGE)

    def test_a_refused_call_from_the_package_is_counted_with_nobody_on_it(self, client, db_session):
        response = client.get(f"{API}/projects", headers={"X-API-Key": "tl_not-a-key", "User-Agent": PACKAGE})
        assert response.status_code == 401

        row = _only(db_session)
        assert (row.signed_in_by, row.key_id, row.user_id, row.role) == (None, None, None, None)
        assert (row.status_code, row.client) == (401, PACKAGE)

    def test_a_refused_call_from_anything_else_is_not_counted(self, client, db_session):
        for name in (OLDER_PACKAGE, BROWSER, "curl/8.7.1", "my-tracelab-mcp/1.0"):
            response = client.get(f"{API}/projects", headers={"X-API-Key": "tl_not-a-key", "User-Agent": name})
            assert response.status_code == 401
        assert client.get(f"{API}/projects").status_code == 401

        assert _rows(db_session) == []

    def test_a_call_that_needs_no_sign_in_is_counted_only_from_the_package(self, client, db_session):
        assert client.get(f"{API}/health", headers={"User-Agent": BROWSER}).status_code == 200
        assert _rows(db_session) == []

        assert client.get(f"{API}/health", headers={"User-Agent": PACKAGE}).status_code == 200
        row = _only(db_session)
        assert (row.kind, row.signed_in_by, row.status_code) == (OTHER, None, 200)

    def test_the_service_account_is_counted_with_its_role(self, client, db_session):
        worker = _user(db_session, "worker@example.com", role=ROLE_SERVICE)
        headers, key = _key(db_session, worker, client_name="python-httpx/0.28.1")

        assert client.get(f"{API}/auth/me", headers=headers).status_code == 200
        # A route for people refuses it, and the refusal is counted too.
        assert client.get(f"{API}/projects", headers=headers).status_code == 403

        rows = _rows(db_session)
        assert [(row.role, row.key_id, row.status_code) for row in rows] == [
            (ROLE_SERVICE, key.id, 200),
            (ROLE_SERVICE, key.id, 403),
        ]

    def test_a_call_to_a_path_that_does_not_exist_is_counted_from_the_package(self, client, db_session):
        assert client.get(f"{API}/no-such-place", headers={"User-Agent": PACKAGE}).status_code == 404

        row = _only(db_session)
        assert (row.kind, row.handler, row.status_code) == (OTHER, None, 404)

    @pytest.mark.parametrize(
        ("key_id", "client_name", "counted"),
        [
            (uuid4(), None, True),
            (uuid4(), BROWSER, True),
            (None, PACKAGE, True),
            (None, "tracelab-mcp/3.0.0 (linux) claude-code/2.1.0", True),
            (None, BROWSER, False),
            (None, OLDER_PACKAGE, False),
            (None, None, False),
            (None, "TraceLab-MCP/2.2.2", False),
            (None, "x tracelab-mcp/2.2.2", False),
        ],
    )
    def test_the_rule_is_a_valid_key_or_the_packages_name(self, key_id, client_name, counted):
        caller = AuthenticatedUser(
            user_id=uuid4(), email="someone@example.com", display_name="someone", role=ROLE_MEMBER, api_key_id=key_id,
        )
        assert is_counted(caller, client_name) is counted
        if key_id is None:
            assert is_counted(None, client_name) is counted


class TestCallsWithNobodySignedInAreBounded:
    """Anyone can send the package's name, so such calls must not be a way to fill the table."""

    REFUSED = {"X-API-Key": "tl_not-a-key", "User-Agent": PACKAGE}

    @pytest.fixture
    def budget_of_three(self, monkeypatch):
        recorder = _Recorder()
        monkeypatch.setattr(access_events, "ANONYMOUS_PER_MINUTE", 3)
        monkeypatch.setattr(access_events, "_anonymous", access_events._AnonymousBudget())
        monkeypatch.setattr(access_events, "logger", recorder)
        return recorder

    def test_only_so_many_are_counted_in_a_minute_and_the_log_says_so_once(self, client, db_session, budget_of_three):
        for _ in range(7):
            assert client.get(f"{API}/projects", headers=self.REFUSED).status_code == 401

        assert len(_rows(db_session)) == 3
        assert len(budget_of_three.warnings) == 1
        assert "3 a minute" in budget_of_three.warnings[0]
        assert budget_of_three.errors == []

    def test_a_signed_in_call_is_counted_whatever_the_others_used_up(self, client, db_session, budget_of_three):
        user = _user(db_session, "agent@example.com")
        key_headers, _ = _key(db_session, user)
        for _ in range(5):
            client.get(f"{API}/projects", headers=self.REFUSED)

        for _ in range(4):
            assert client.get(f"{API}/projects", headers=key_headers).status_code == 200
            assert client.get(f"{API}/projects", headers=_token(user, PACKAGE)).status_code == 200

        rows = _rows(db_session)
        assert [row.signed_in_by for row in rows].count(None) == 3
        assert [row.signed_in_by for row in rows].count(KEY) == 4
        assert [row.signed_in_by for row in rows].count(SIGNED_IN) == 4

    def test_the_next_minute_starts_afresh(self, client, db_session, budget_of_three, monkeypatch):
        clock = {"now": 1_000_000.0}
        monkeypatch.setattr(access_events, "_anonymous", access_events._AnonymousBudget(clock=lambda: clock["now"]))
        for _ in range(5):
            client.get(f"{API}/projects", headers=self.REFUSED)
        assert len(_rows(db_session)) == 3

        clock["now"] += 61
        for _ in range(5):
            client.get(f"{API}/projects", headers=self.REFUSED)

        assert len(_rows(db_session)) == 6
        assert len(budget_of_three.warnings) == 2

    def test_the_budget_is_thirty_a_minute(self):
        assert access_events.ANONYMOUS_PER_MINUTE == 30


# --------------------------------------------------------------------------- kinds

_ID = "5f0c1a52-3f4e-4c0e-9d0a-6f6f2d1c9a11"

KIND_OF_CALL = [
    ("GET", f"/missions/{_ID}/status", "mission_status"),
    ("POST", "/evidence/capture", "evidence_capture"),
    ("PUT", "/evidence/notes/summary", "session_note"),
    ("PUT", "/evidence/notes/2026/12/25", "session_note"),
    ("POST", "/missions", "mission_create"),
    ("POST", "/missions/create-and-submit", "mission_create_submit"),
    ("POST", f"/missions/{_ID}/submit", "mission_submit"),
    ("POST", "/documents/upload", "document_upload"),
    ("POST", "/documents", "document_upload"),
    ("POST", "/evidence/promote", "session_promote"),
    ("GET", f"/documents/{_ID}/chunks", "document_chunks"),
    ("GET", f"/documents/{_ID}/content", "document_content"),
    ("GET", f"/documents/{_ID}", "document"),
    ("GET", f"/reports/{_ID}", "report"),
    ("GET", "/evidence", "ledger_list"),
    ("GET", "/evidence/search", "ledger_search"),
    ("GET", f"/evidence/{_ID}", "ledger_entry"),
    ("POST", "/retrieval/search", "document_search"),
    ("POST", "/search", "document_search"),
    ("POST", "/pedr/search", "document_search"),
    ("POST", "/search/ask", "ask"),
    ("POST", "/pedr/preflight", "preflight"),
    ("GET", "/saved-searches", "saved_search"),
    ("POST", f"/saved-searches/{_ID}/execute", "saved_search"),
    ("GET", "/graph/neighborhood", "relationship_graph"),
    ("GET", "/graph/stats", "relationship_graph"),
    ("GET", f"/missions/{_ID}/related", "relationship_graph"),
    ("GET", "/pedr/related/urn:example:1", "relationship_graph"),
    ("POST", "/librarian/turns", "librarian"),
    ("GET", "/librarian/reports/sources", "librarian"),
    ("POST", "/librarian/descriptions/draft", "librarian"),
    # Everything without a name of its own.
    ("GET", "/projects", OTHER),
    ("GET", "/missions", OTHER),
    ("GET", f"/missions/{_ID}", OTHER),
    ("GET", f"/missions/{_ID}/contract-preview", OTHER),
    ("GET", "/navigation/search", OTHER),
    ("GET", "/reports", OTHER),
    ("GET", f"/reports/{_ID}/export", OTHER),
    ("GET", "/documents", OTHER),
    ("POST", f"/documents/{_ID}/process", OTHER),
    ("GET", "/home", OTHER),
    ("GET", "/activity/summary", OTHER),
    ("GET", "/auth/me", OTHER),
    ("GET", "/search/history", OTHER),
    ("POST", "/synthesize", OTHER),
]


class TestKinds:
    @pytest.mark.parametrize(("method", "path", "kind"), KIND_OF_CALL)
    def test_a_call_is_counted_under_the_kind_of_its_route(self, client, db_session, method, path, kind):
        """Whatever the call's outcome: most of these are refused for a missing body or row."""
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)

        response = client.request(method, f"{API}{path}", headers=headers)

        assert response.status_code != 405, "the path or method of this case is wrong"
        row = _only(db_session)
        assert row.kind == kind
        assert row.method == method
        assert row.status_code == response.status_code

    def test_every_kind_has_a_fixed_name(self):
        assert KINDS == (
            "mission_status",
            "evidence_capture",
            "session_note",
            "mission_create",
            "mission_create_submit",
            "mission_submit",
            "document_upload",
            "session_promote",
            "document_chunks",
            "document_content",
            "document",
            "report",
            "ledger_list",
            "ledger_search",
            "ledger_entry",
            "document_search",
            "ask",
            "preflight",
            "saved_search",
            "relationship_graph",
            "librarian",
            OTHER,
        )
        assert len(set(KINDS)) == len(KINDS)
        assert all(len(kind) <= 32 for kind in KINDS)

    def test_every_name_is_used_and_nothing_is_given_an_unknown_one(self):
        given = set(KIND_OF_HANDLER.values()) | set(KIND_OF_MODULE.values())
        assert given == set(KINDS) - {OTHER}

    def test_every_route_function_named_in_the_table_exists(self):
        """A renamed route function would otherwise fall silently into "other"."""
        for handler in KIND_OF_HANDLER:
            module_name, _, function = handler.rpartition(".")
            if not module_name.startswith("app."):
                module_name = f"app.api.v1.{module_name}"
            module = importlib.import_module(module_name)
            endpoint = getattr(module, function)
            assert callable(endpoint), handler
            assert handler_name(endpoint) == handler
            assert kind_of(endpoint) == KIND_OF_HANDLER[handler]
        for module_name in KIND_OF_MODULE:
            importlib.import_module(f"app.api.v1.{module_name}")

    def test_the_cases_above_cover_every_named_route(self):
        """Each function in the table is reached by at least one case, through the API."""
        kinds_reached = {kind for _, _, kind in KIND_OF_CALL}
        assert kinds_reached == set(KINDS)
        assert len([case for case in KIND_OF_CALL if case[2] not in (OTHER, "librarian", "saved_search")]) >= len(
            KIND_OF_HANDLER
        )

    def test_a_call_that_reaches_no_function_is_other(self):
        assert kind_of(None) == OTHER
        assert handler_name(None) is None

    def test_the_handler_is_kept_so_that_other_can_be_read(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)

        client.get(f"{API}/navigation/search", headers=headers, params={"q": "ledger"})
        client.get(f"{API}/missions/{_ID}/status", headers=headers)
        client.post(f"{API}/documents", headers=headers)

        assert [(row.kind, row.handler) for row in _rows(db_session)] == [
            (OTHER, "navigation_search.search_navigation"),
            ("mission_status", "missions.get_mission_status"),
            ("document_upload", "app.onboarding.api.register_document"),
        ]

    def test_a_document_registered_by_path_keeps_its_project(self, client, db_session):
        user = _user(db_session, "agent@example.com", role=ROLE_ADMIN)
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)

        response = client.post(
            f"{API}/documents", headers=headers,
            json={"project_id": str(project.id), "name": "notes.md", "file_path": "no-such-file.md"},
        )

        row = _only(db_session)
        assert (row.kind, row.project_id, row.status_code) == ("document_upload", project.id, response.status_code)


# --------------------------------------------------------------------------- what a row holds


class TestWhatARowHolds:
    def test_the_tool_call_id_is_kept(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        tool_call = str(uuid4())

        client.get(f"{API}/projects", headers={**headers, "X-TraceLab-Tool-Call": tool_call})
        client.get(f"{API}/projects", headers=headers)

        assert [row.tool_call for row in _rows(db_session)] == [tool_call, None]

    @pytest.mark.parametrize(
        ("sent", "kept"),
        [
            ("  abc-123  ", "abc-123"),
            ("a" * 100, "a" * 64),
            ("id with\ttab", "id withtab"),
            ("", None),
            ("   ", None),
        ],
    )
    def test_a_tool_call_id_is_kept_trimmed_printable_and_bounded(self, client, db_session, sent, kept):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)

        client.get(f"{API}/projects", headers={**headers, "X-TraceLab-Tool-Call": sent})

        assert _only(db_session).tool_call == kept

    @pytest.mark.parametrize(
        ("sent", "kept"),
        [("benchmark", BENCHMARK), ("Benchmark", BENCHMARK), (" benchmark ", BENCHMARK), ("load-test", None), ("", None)],
    )
    def test_a_benchmark_call_is_stored_with_that_label_and_nothing_else_is(self, client, db_session, sent, kept):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)

        client.get(f"{API}/projects", headers={**headers, "X-TraceLab-Purpose": sent})

        assert _only(db_session).purpose == kept

    def test_no_label_is_stored_when_none_is_sent(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)

        client.get(f"{API}/projects", headers=headers)

        assert _only(db_session).purpose is None

    def test_a_long_client_name_is_stored_clean_and_cut(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user, client_name="tracelab-mcp/9.9.9 " + "x" * 400)

        client.get(f"{API}/projects", headers=headers)

        stored = _only(db_session).client
        assert len(stored) == CLIENT_MAX_LENGTH
        assert stored.startswith("tracelab-mcp/9.9.9 xxx")

    def test_the_project_named_in_the_address_is_kept(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)

        assert client.get(f"{API}/evidence", headers=headers, params={"project_id": str(project.id)}).status_code == 200
        assert client.get(f"{API}/projects/{project.id}", headers=headers).status_code == 200
        client.get(f"{API}/evidence", headers=headers, params={"project_id": "not-an-id"})
        client.get(f"{API}/projects", headers=headers)

        assert [row.project_id for row in _rows(db_session)] == [project.id, project.id, None, None]

    def test_the_project_named_in_the_body_is_kept(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)

        assert _capture(client, headers, project, "session-one", ["The sky is blue"]).status_code == 201

        row = _only(db_session)
        assert (row.kind, row.project_id, row.status_code, row.result_count) == ("evidence_capture", project.id, 201, 1)

    def test_a_mission_status_call_keeps_its_mission_and_project(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)
        mission = _mission(db_session, project, user)

        assert client.get(f"{API}/missions/{mission.id}/status", headers=headers).status_code == 200
        missing = uuid4()
        assert client.get(f"{API}/missions/{missing}/status", headers=headers).status_code == 404

        rows = _rows(db_session)
        assert [(row.kind, row.mission_id, row.project_id, row.status_code) for row in rows] == [
            ("mission_status", mission.id, project.id, 200),
            ("mission_status", missing, None, 404),
        ]

    def test_a_ledger_search_keeps_how_many_entries_it_returned(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)
        _capture(client, headers, project, "session-one", ["Copper prices rose in March", "Copper demand fell in April"])
        db_session.query(AccessEvent).delete()
        db_session.commit()

        params = {"project_id": str(project.id)}
        found = client.get(f"{API}/evidence/search", headers=headers, params={**params, "q": "copper"})
        nothing = client.get(f"{API}/evidence/search", headers=headers, params={**params, "q": "zinc"})
        one_a_page = client.get(f"{API}/evidence/search", headers=headers, params={**params, "q": "copper", "page_size": 1})
        past_the_end = client.get(
            f"{API}/evidence/search", headers=headers, params={**params, "q": "copper", "page": 9},
        )
        refused = client.get(f"{API}/evidence/search", headers=headers, params=params)

        assert [r.status_code for r in (found, nothing, one_a_page, past_the_end, refused)] == [200, 200, 200, 200, 422]
        assert found.json()["total"] == 2
        assert [(row.kind, row.result_count, row.status_code) for row in _rows(db_session)] == [
            ("ledger_search", 2, 200),
            ("ledger_search", 0, 200),
            ("ledger_search", 1, 200),
            ("ledger_search", 0, 200),
            ("ledger_search", None, 422),
        ]

    def test_a_ledger_list_keeps_how_many_entries_and_notes_it_returned(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)
        _capture(client, headers, project, "session-one", ["First claim", "Second claim", "Third claim"])
        note = client.put(
            f"{API}/evidence/notes/summary",
            headers=headers,
            json={"project_id": str(project.id), "session_key": "session-one", "content": "What was found."},
        )
        assert note.status_code == 200, note.text
        db_session.query(AccessEvent).delete()
        db_session.commit()

        listed = client.get(f"{API}/evidence", headers=headers, params={"project_id": str(project.id)})

        assert listed.status_code == 200
        assert (len(listed.json()["entries"]), len(listed.json()["notes"])) == (3, 1)
        assert _only(db_session).result_count == 4

    def test_the_text_searched_for_is_not_stored_only_its_length(self, client, db_session):
        assert settings.access_events_store_query is False
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)

        client.get(
            f"{API}/evidence/search", headers=headers, params={"project_id": str(project.id), "q": "  copper prices  "},
        )

        row = _only(db_session)
        assert row.query_length == len("copper prices")
        assert row.query_text is None

    def test_the_length_leaves_out_the_space_around_what_was_asked(self, client, db_session, monkeypatch):
        """The ask route takes the question as it was sent, so the trimming here is the row's own."""
        from app.api.v1 import search as search_routes
        from app.services.corpus_qa import CorpusAnswer

        monkeypatch.setattr(settings, "access_events_store_query", True)
        monkeypatch.setattr(
            search_routes,
            "answer_question",
            lambda *args, **kwargs: CorpusAnswer(passages=[], citations=[], no_evidence=True),
        )
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)

        answered = client.post(
            f"{API}/search/ask",
            headers=headers,
            json={"project_id": str(project.id), "question": "  What moved copper?\n"},
        )

        assert answered.status_code == 200
        row = _only(db_session)
        assert (row.kind, row.query_length, row.query_text) == ("ask", len("What moved copper?"), "What moved copper?")
        assert (row.project_id, row.result_count) == (project.id, 0)

    def test_the_text_is_stored_when_storing_is_switched_on(self, client, db_session, monkeypatch):
        monkeypatch.setattr(settings, "access_events_store_query", True)
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)

        client.get(f"{API}/evidence/search", headers=headers, params={"project_id": str(project.id), "q": "copper prices"})
        client.get(f"{API}/projects", headers=headers)

        rows = _rows(db_session)
        assert [(row.query_length, row.query_text) for row in rows] == [(13, "copper prices"), (None, None)]

    def test_the_switch_is_read_from_the_environment_and_is_off_unless_set(self, monkeypatch):
        from app.core.config import Settings

        monkeypatch.delenv("ACCESS_EVENTS_STORE_QUERY", raising=False)
        assert Settings().access_events_store_query is False
        monkeypatch.setenv("ACCESS_EVENTS_STORE_QUERY", "true")
        assert Settings().access_events_store_query is True

    def test_a_row_is_timed_from_the_calls_arrival_and_says_how_long_it_took(self, client, db_session, monkeypatch):
        import time as clock

        from app.api.v1 import projects

        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        real = projects.accessible_filter

        def slow(*args, **kwargs):
            clock.sleep(0.4)
            return real(*args, **kwargs)

        monkeypatch.setattr(projects, "accessible_filter", slow)
        before = datetime.utcnow()

        assert client.get(f"{API}/projects", headers=headers, params={"search": "slow"}).status_code == 200

        after = datetime.utcnow()
        row = _only(db_session)
        assert before <= row.occurred_at <= before + timedelta(seconds=0.35), "the time is the arrival, not the end"
        assert 400 <= row.duration_ms <= (after - before).total_seconds() * 1000 + 1

    def test_a_call_that_returns_no_list_has_no_result_count(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)

        client.get(f"{API}/auth/me", headers=headers)

        row = _only(db_session)
        assert (row.result_count, row.query_length, row.project_id, row.mission_id) == (None, None, None, None)

    def test_a_row_holds_nothing_but_these_columns(self):
        assert [column.name for column in AccessEvent.__table__.columns] == [
            "id",
            "occurred_at",
            "kind",
            "handler",
            "method",
            "status_code",
            "duration_ms",
            "signed_in_by",
            "key_id",
            "user_id",
            "role",
            "client",
            "tool_call",
            "project_id",
            "mission_id",
            "result_count",
            "purpose",
            "query_length",
            "query_text",
        ]
        assert AccessEvent.__table__.foreign_keys == set(), "a count must outlive the key, user or project it names"
        assert AccessEvent.__table__.c.client.type.length == CLIENT_MAX_LENGTH


# --------------------------------------------------------------------------- never the caller's problem


class TestCountingNeverFailsTheCaller:
    def test_a_row_that_cannot_be_written_is_logged_and_the_answer_is_unchanged(self, client, db_session, monkeypatch):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        expected = client.get(f"{API}/projects", headers=headers)
        db_session.query(AccessEvent).delete()
        db_session.commit()

        def broken_session():
            raise RuntimeError("the database is away")

        recorder = _Recorder()
        monkeypatch.setattr(access_events, "SessionLocal", broken_session)
        monkeypatch.setattr(access_events, "logger", recorder)

        response = client.get(f"{API}/projects", headers=headers)

        assert (response.status_code, response.json()) == (expected.status_code, expected.json())
        assert len(recorder.errors) == 1
        assert "not counted" in recorder.errors[0]
        monkeypatch.undo()
        assert _rows(db_session) == []

    def test_the_log_of_a_failed_write_holds_none_of_what_the_row_held(self, client, db_session, monkeypatch):
        """With storing switched on a row holds what was searched for, and the database's own
        error repeats the statement, its values and the failing row."""
        from sqlalchemy.exc import IntegrityError

        monkeypatch.setattr(settings, "access_events_store_query", True)
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)
        recorder = _Recorder()
        monkeypatch.setattr(access_events, "logger", recorder)

        def refused(values):
            raise IntegrityError(
                "INSERT INTO access_events (query_text) VALUES (%(query_text)s)",
                values,
                Exception('null value in column "kind" violates not-null constraint\nDETAIL:  Failing row contains (copper tariffs).'),
            )

        monkeypatch.setattr(access_events, "_write", refused)

        response = client.get(
            f"{API}/evidence/search", headers=headers, params={"project_id": str(project.id), "q": "copper tariffs"},
        )

        assert response.status_code == 200
        assert len(recorder.errors) == 1
        assert "copper tariffs" not in recorder.errors[0]
        assert str(project.id) not in recorder.errors[0]
        assert 'null value in column "kind" violates not-null constraint' in recorder.errors[0]
        assert "GET evidence.search_evidence answered 200" in recorder.errors[0]
        assert recorder.tracebacks == [False], "the traceback of a database error repeats the row"

    def test_a_fault_that_is_not_the_databases_is_logged_with_where_it_happened(self, client, db_session, monkeypatch):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        recorder = _Recorder()
        monkeypatch.setattr(access_events, "logger", recorder)

        def broken(values):
            raise RuntimeError("no thread to run on")

        monkeypatch.setattr(access_events, "_write", broken)

        assert client.get(f"{API}/projects", headers=headers).status_code == 200
        assert "RuntimeError: no thread to run on" in recorder.errors[0]
        assert recorder.tracebacks == [True]

    def test_a_missing_table_costs_the_caller_nothing(self, client, db_session, monkeypatch):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        recorder = _Recorder()
        monkeypatch.setattr(access_events, "logger", recorder)
        AccessEvent.__table__.drop(bind=engine)
        try:
            response = client.get(f"{API}/projects", headers=headers)
            again = client.get(f"{API}/projects", headers=headers)
        finally:
            Base.metadata.create_all(bind=engine, tables=[AccessEvent.__table__])

        assert (response.status_code, again.status_code) == (200, 200)
        assert len(recorder.errors) == 2

    def test_a_fault_while_the_row_is_being_made_costs_the_caller_nothing(self, client, db_session, monkeypatch):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        recorder = _Recorder()
        monkeypatch.setattr(access_events, "logger", recorder)

        def broken(*args, **kwargs):
            raise RuntimeError("a fault in the counting code")

        monkeypatch.setattr(access_events, "_row_for", broken)

        response = client.get(f"{API}/projects", headers=headers)

        assert response.status_code == 200
        assert len(recorder.errors) == 1

    def test_a_call_that_breaks_the_server_is_counted_as_failed_and_still_breaks(self, db_session, monkeypatch):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)

        def broken(*args, **kwargs):
            raise RuntimeError("the route itself failed")

        monkeypatch.setattr("app.api.v1.projects.accessible_filter", broken, raising=True)
        with TestClient(app, raise_server_exceptions=False) as quiet_client:
            response = quiet_client.get(f"{API}/projects", headers=headers)

        assert response.status_code == 500
        row = _only(db_session)
        assert (row.status_code, row.kind, row.signed_in_by) == (500, OTHER, KEY)

    def test_notes_made_outside_any_request_are_ignored(self):
        access_events.note(project_id=uuid4(), mission_id=uuid4(), results=3, query="anything")
        access_events.note_caller(None)

    def test_one_requests_notes_do_not_reach_another(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)

        client.get(f"{API}/evidence/search", headers=headers, params={"project_id": str(project.id), "q": "copper"})
        client.get(f"{API}/auth/me", headers=headers)

        rows = _rows(db_session)
        assert (rows[0].result_count, rows[0].query_length, rows[0].project_id) == (0, 6, project.id)
        assert (rows[1].result_count, rows[1].query_length, rows[1].project_id) == (None, None, None)


# --------------------------------------------------------------------------- kept 180 days


def _old_row(db, age: timedelta, **extra) -> AccessEvent:
    row = AccessEvent(
        occurred_at=datetime.utcnow() - age, kind=OTHER, method="GET", status_code=200, **extra,
    )
    db.add(row)
    db.commit()
    return row


class TestRowsAreKept180Days:
    def test_the_period_is_180_days(self):
        assert KEEP_DAYS == 180

    def test_rows_older_than_the_period_are_removed_and_the_rest_stay(self, db_session):
        gone = _old_row(db_session, timedelta(days=180, minutes=1))
        long_gone = _old_row(db_session, timedelta(days=400))
        kept = _old_row(db_session, timedelta(days=179, hours=23))
        fresh = _old_row(db_session, timedelta(minutes=1))
        ids = {name: row.id for name, row in (("gone", gone), ("long_gone", long_gone), ("kept", kept), ("fresh", fresh))}

        removed = prune(db_session)

        assert removed == 2
        assert {row.id for row in _rows(db_session)} == {ids["kept"], ids["fresh"]}
        assert prune(db_session) == 0

    def test_the_period_is_counted_from_the_time_given(self, db_session):
        _old_row(db_session, timedelta(days=10))
        now = datetime.utcnow() + timedelta(days=171)

        assert prune(db_session, now=now) == 1

    def test_a_row_exactly_as_old_as_the_period_is_kept(self, db_session):
        now = datetime(2027, 6, 1, 12, 0, 0)
        on_the_line = AccessEvent(occurred_at=now - timedelta(days=180), kind=OTHER, method="GET", status_code=200)
        just_past_it = AccessEvent(
            occurred_at=now - timedelta(days=180, seconds=1), kind=OTHER, method="GET", status_code=200,
        )
        db_session.add_all([on_the_line, just_past_it])
        db_session.commit()
        kept = on_the_line.id

        assert prune(db_session, now=now) == 1
        assert [row.id for row in _rows(db_session)] == [kept]

    def test_the_regular_background_pass_removes_them(self, db_session):
        from app.services import reconciler_scheduler

        _old_row(db_session, timedelta(days=181))
        _old_row(db_session, timedelta(days=1))

        counts = reconciler_scheduler.run_reconciliation_once()

        assert counts["access_events_pruned"] == 1
        assert len(_rows(db_session)) == 1

    def test_a_failed_removal_does_not_stop_the_rest_of_the_pass(self, db_session, monkeypatch):
        from app.services import reconciler_scheduler

        def broken(*args, **kwargs):
            raise RuntimeError("the table is locked")

        recorder = _Recorder()
        monkeypatch.setattr(access_events, "prune", broken)
        monkeypatch.setattr(reconciler_scheduler, "logger", recorder)

        counts = reconciler_scheduler.run_reconciliation_once()

        assert counts["access_events_pruned"] == 0
        assert counts["failed"] == 0
        assert len(recorder.errors) == 1


# --------------------------------------------------------------------------- the row is written from the ledger and routes as they are


class TestRoutesLeaveWhatTheyKnow:
    def test_a_capture_counts_the_entries_it_wrote(self, client, db_session):
        user = _user(db_session, "agent@example.com")
        headers, key = _key(db_session, user)
        project = _project(db_session, user)

        assert _capture(client, headers, project, "session-one", ["One", "Two", "Three"]).status_code == 201

        row = _only(db_session)
        assert (row.kind, row.result_count, row.project_id, row.key_id) == ("evidence_capture", 3, project.id, key.id)
        entries = db_session.query(LedgerEntry).all()
        assert {entry.writer_key_id for entry in entries} == {key.id}

    def test_a_mission_made_and_submitted_keeps_its_project(self, client, db_session):
        user = _user(db_session, "agent@example.com", role=ROLE_ADMIN)
        headers, _ = _key(db_session, user)
        project = _project(db_session, user)
        payload = {
            "mission_id": f"READS-{uuid4().hex[:8]}",
            "title": "Counting check",
            "objective": "Find out whether a submitted mission keeps its project on the count.",
            "success_criteria": ["The row names the project"],
            "project_id": str(project.id),
        }

        created = client.post(f"{API}/missions", headers=headers, json=payload)
        assert created.status_code == 201, created.text
        submitted = client.post(f"{API}/missions/{created.json()['id']}/submit", headers=headers)

        rows = _rows(db_session)
        assert [(row.kind, row.project_id) for row in rows] == [
            ("mission_create", project.id),
            ("mission_submit", project.id),
        ]
        assert rows[0].mission_id is None or isinstance(rows[0].mission_id, UUID)
        assert rows[1].mission_id == UUID(created.json()["id"])
        assert rows[1].status_code == submitted.status_code
