"""New missions, ledger entries, reports and documents record how they were written.

Each new row says whether it was written with a key, with a signed-in token, or by the
server itself. A row written with a key keeps that key's id and a copy of its name, so the
record survives the key: keys are deleted outright when they are revoked. The client the
request named itself as is kept whenever there was one.

These values are for attribution only. Nothing reads them to decide access.
"""

from __future__ import annotations

import ast
import re
import textwrap
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.attribution import (
    CLIENT_MAX_LENGTH,
    KEY,
    SERVER,
    SERVER_WRITER,
    SIGNED_IN,
    Writer,
    client_string,
    written_by,
)
from app.core.config import settings
from app.core.database import Base
from app.core.security import (
    ROLE_MEMBER,
    AuthenticatedUser,
    _validate_api_key,
    create_access_token,
    generate_api_key,
    get_key_prefix,
    hash_api_key,
)
from app.main import app
from app.models.api_key import APIKey
from app.models.document import Document
from app.models.evidence_ledger import LedgerEntry
from app.models.mission import Mission
from app.models.project import Project
from app.models.report import Report
from app.models.space_member import SpaceMember
from app.models.user import User
from app.models.workspace import Workspace
from tests.test_deepsearch_ingestion import _mission_request as ingest_mission_request
from tests.test_deepsearch_ingestion import _seed_documents as ingest_seed_documents
from tests.test_home_api import mission as home_mission
from tests.test_reports_api import MockSynthesisService
from tests.test_reports_api import _create_test_chunk as reports_chunk
from tests.test_reports_api import _create_test_document as reports_document
from tests.test_reports_api import _create_test_project as reports_project

API = settings.api_v1_prefix
PACKAGE = "tracelab-mcp/2.2.2 (darwin)"
BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15"
KEY_NAME = "Research agent"
_HASH = "placeholder-not-a-real-hash"

WRITER_COLUMNS = ("writer_kind", "writer_key_id", "writer_key_name", "writer_client")
WRITTEN_TABLES = ("missions", "ledger_entries", "reports", "documents")


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def rbac_on(monkeypatch):
    monkeypatch.setattr(settings, "rbac_enabled", True)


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


def _key(db, user: User, *, name: str = KEY_NAME, client_name: str | None = PACKAGE):
    """A key for the user: the headers that use it, and its row."""
    plain = generate_api_key()
    row = APIKey(user_id=user.id, name=name, key_hash=hash_api_key(plain), key_prefix=get_key_prefix(plain))
    db.add(row)
    db.commit()
    db.refresh(row)
    headers = {"X-API-Key": plain}
    if client_name is not None:
        headers["User-Agent"] = client_name
    return headers, row


def _project(db, member: User, *, name: str = "Attribution project") -> Project:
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


def _mission_payload(project: Project, **extra) -> dict:
    return {
        "mission_id": f"WHO-{uuid4().hex[:8]}",
        "title": "Attribution check",
        "objective": "Find out which caller wrote this mission.",
        "success_criteria": ["The row says how it was written"],
        "project_id": str(project.id),
        **extra,
    }


def _writer(row) -> tuple:
    return tuple(getattr(row, column) for column in WRITER_COLUMNS)


def _fresh(db, model, identity):
    db.expire_all()
    return db.get(model, identity)


# --------------------------------------------------------------------------- the value


class TestWriter:
    def test_a_key_caller_is_recorded_with_the_key_and_a_copy_of_its_name(self):
        key_id = uuid4()
        user = AuthenticatedUser(
            user_id=uuid4(), email="agent@example.com", display_name="agent", role=ROLE_MEMBER,
            api_key_id=key_id, api_key_name=KEY_NAME, client=PACKAGE,
        )
        assert Writer.of(user) == Writer(KEY, key_id=key_id, key_name=KEY_NAME, client=PACKAGE)

    def test_a_token_caller_is_recorded_without_a_key(self):
        user = AuthenticatedUser(
            user_id=uuid4(), email="person@example.com", display_name="person", role=ROLE_MEMBER, client=BROWSER,
        )
        assert Writer.of(user) == Writer(SIGNED_IN, key_id=None, key_name=None, client=BROWSER)

    def test_the_server_has_no_key_and_no_client(self):
        assert Writer(SERVER, key_id=None, key_name=None, client=None) == SERVER_WRITER

    def test_the_columns_for_a_new_row_are_exactly_the_four(self):
        key_id = uuid4()
        assert written_by(Writer(KEY, key_id=key_id, key_name=KEY_NAME, client=PACKAGE)) == {
            "writer_kind": "key",
            "writer_key_id": key_id,
            "writer_key_name": KEY_NAME,
            "writer_client": PACKAGE,
        }
        assert written_by(SERVER_WRITER) == {
            "writer_kind": "server", "writer_key_id": None, "writer_key_name": None, "writer_client": None,
        }

    def test_an_unknown_writer_leaves_every_column_empty(self):
        assert written_by(None) == dict.fromkeys(WRITER_COLUMNS)

    @pytest.mark.parametrize(
        ("raw", "kept"),
        [
            (PACKAGE, PACKAGE),
            (f"  {PACKAGE}  ", PACKAGE),
            (None, None),
            ("", None),
            ("   ", None),
            ("tracelab-mcp/3.0.0\r\n(darwin)\x00 claude-code/2.1.0\x7f", "tracelab-mcp/3.0.0(darwin) claude-code/2.1.0"),
            ("x" * (CLIENT_MAX_LENGTH + 50), "x" * CLIENT_MAX_LENGTH),
            ("  " + "y" * CLIENT_MAX_LENGTH + "  ", "y" * CLIENT_MAX_LENGTH),
            # A space that lands on the cut is not kept as the last character.
            ("a" * (CLIENT_MAX_LENGTH - 1) + " b", "a" * (CLIENT_MAX_LENGTH - 1)),
        ],
    )
    def test_a_client_string_is_kept_trimmed_printable_and_bounded(self, raw, kept):
        assert client_string(raw) == kept

    def test_the_bound_fits_the_columns_that_hold_it(self):
        assert CLIENT_MAX_LENGTH == 200
        for table in WRITTEN_TABLES:
            assert Base.metadata.tables[table].c.writer_client.type.length == CLIENT_MAX_LENGTH
        assert Base.metadata.tables["api_keys"].c.last_client.type.length == CLIENT_MAX_LENGTH


# --------------------------------------------------------------------------- signing in


class TestSignIn:
    def test_a_key_sign_in_carries_the_keys_name_and_the_client(self, db_session):
        member = _user(db_session, "key-caller@example.com")
        headers, row = _key(db_session, member)

        principal = _validate_api_key(headers["X-API-Key"], client=PACKAGE)

        assert principal is not None
        assert principal.api_key_id == row.id
        assert principal.api_key_name == KEY_NAME
        assert principal.client == PACKAGE

    def test_a_key_sign_in_without_a_client_still_works(self, db_session):
        member = _user(db_session, "quiet-caller@example.com")
        headers, row = _key(db_session, member)

        principal = _validate_api_key(headers["X-API-Key"])

        assert principal is not None
        assert (principal.api_key_id, principal.api_key_name, principal.client) == (row.id, KEY_NAME, None)

    def test_a_key_keeps_the_client_it_was_last_used_by(self, client, db_session):
        member = _user(db_session, "last-client@example.com")
        headers, row = _key(db_session, member)
        assert row.last_client is None

        assert client.get(f"{API}/auth/me", headers=headers).status_code == 200

        row = _fresh(db_session, APIKey, row.id)
        assert row.last_client == PACKAGE
        assert row.last_used_at is not None

    def test_a_different_client_replaces_it_at_once(self, client, db_session):
        """Last-used time is written at most once a minute; a change of client does not wait for that."""
        member = _user(db_session, "two-clients@example.com")
        headers, row = _key(db_session, member)
        assert client.get(f"{API}/auth/me", headers=headers).status_code == 200
        first_used = _fresh(db_session, APIKey, row.id).last_used_at

        other = "tracelab-mcp/3.0.0 (linux) claude-code/2.1.0"
        assert client.get(f"{API}/auth/me", headers={**headers, "User-Agent": other}).status_code == 200

        row = _fresh(db_session, APIKey, row.id)
        assert row.last_client == other
        assert row.last_used_at >= first_used

    def test_a_change_of_client_is_written_with_its_own_time(self, client, db_session):
        """The time and the client are one pair: they describe the same request."""
        member = _user(db_session, "pair@example.com")
        headers, row = _key(db_session, member)
        half_a_minute_ago = datetime.utcnow() - timedelta(seconds=30)
        row.last_used_at, row.last_client = half_a_minute_ago, "node"
        db_session.commit()

        assert client.get(f"{API}/auth/me", headers=headers).status_code == 200

        row = _fresh(db_session, APIKey, row.id)
        assert row.last_client == PACKAGE
        assert row.last_used_at - half_a_minute_ago > timedelta(seconds=25)

    def test_the_same_client_after_a_minute_moves_the_time(self, client, db_session):
        member = _user(db_session, "a-minute-on@example.com")
        headers, row = _key(db_session, member)
        two_minutes_ago = datetime.utcnow() - timedelta(minutes=2)
        row.last_used_at, row.last_client = two_minutes_ago, PACKAGE
        db_session.commit()

        assert client.get(f"{API}/auth/me", headers=headers).status_code == 200

        row = _fresh(db_session, APIKey, row.id)
        assert row.last_client == PACKAGE
        assert row.last_used_at - two_minutes_ago > timedelta(seconds=110)

    def test_a_long_client_with_a_tab_in_it_is_stored_clean_and_cut(self, client, db_session, rbac_on):
        """What the request sends is cleaned before it reaches the key or a row: a column holds 200."""
        member = _user(db_session, "long-client@example.com")
        headers, row = _key(db_session, member, client_name="tracelab-mcp/9.9.9\t(darwin) " + "x" * 300)
        kept = ("tracelab-mcp/9.9.9(darwin) " + "x" * 300)[:CLIENT_MAX_LENGTH]

        created = client.post(f"{API}/missions", json=_mission_payload(_project(db_session, member)), headers=headers)

        assert created.status_code == 201, created.text
        assert _fresh(db_session, APIKey, row.id).last_client == kept
        assert _fresh(db_session, Mission, created.json()["id"]).writer_client == kept

    def test_a_client_name_outside_ascii_does_no_harm(self, client, db_session, rbac_on):
        """Headers are read as Latin-1, so such a name may not read as it was typed. It is still clean and bounded."""
        member = _user(db_session, "accented@example.com")
        headers, row = _key(db_session, member, client_name=None)
        sent = {**headers, "User-Agent": "agent-\u00e9-\u540d\u524d/1.0".encode()}

        created = client.post(f"{API}/missions", json=_mission_payload(_project(db_session, member)), headers=sent)

        assert created.status_code == 201, created.text
        stored = _fresh(db_session, APIKey, row.id).last_client
        assert stored.startswith("agent-") and stored.endswith("/1.0")
        assert stored.isprintable() and len(stored) <= CLIENT_MAX_LENGTH
        assert _fresh(db_session, Mission, created.json()["id"]).writer_client == stored

    def test_the_sse_sign_in_carries_the_client_too(self, db_session):
        """A token in the query string, as the browser's event stream sends it."""
        import asyncio

        from starlette.requests import Request

        from app.core.security import require_authenticated_user_sse

        member = _user(db_session, "stream@example.com")
        request = Request({"type": "http", "headers": [(b"user-agent", BROWSER.encode())], "query_string": b""})

        principal = asyncio.run(
            require_authenticated_user_sse(
                credentials=None, x_api_key=None, token=create_access_token(subject=str(member.id)), request=request,
            )
        )

        assert (principal.user_id, principal.api_key_id, principal.client) == (member.id, None, BROWSER)

    def test_the_same_client_within_a_minute_writes_nothing(self, client, db_session):
        member = _user(db_session, "steady-client@example.com")
        headers, row = _key(db_session, member)
        assert client.get(f"{API}/auth/me", headers=headers).status_code == 200
        first_used = _fresh(db_session, APIKey, row.id).last_used_at

        assert client.get(f"{API}/auth/me", headers=headers).status_code == 200

        row = _fresh(db_session, APIKey, row.id)
        assert (row.last_client, row.last_used_at) == (PACKAGE, first_used)

    def test_the_key_list_serves_the_last_client(self, client, db_session):
        member = _user(db_session, "key-list@example.com")
        headers, row = _key(db_session, member)
        assert client.get(f"{API}/auth/me", headers=headers).status_code == 200

        listed = client.get(f"{API}/auth/api-keys", headers=_token(member))

        assert listed.status_code == 200, listed.text
        [entry] = listed.json()["keys"]
        assert entry["id"] == str(row.id)
        assert entry["last_client"] == PACKAGE

    def test_the_key_list_is_the_callers_own(self, client, db_session):
        """Another person's key, and the client that used it, are not in the list."""
        owner = _user(db_session, "key-owner@example.com")
        other = _user(db_session, "someone-else@example.com")
        owner_headers, owner_key = _key(db_session, owner, name="The owner's key")
        _, other_key = _key(db_session, other, name="Someone else's key", client_name="a-client-nobody-else-sees/1.0")
        other_key.last_client = "a-client-nobody-else-sees/1.0"
        db_session.commit()
        assert client.get(f"{API}/auth/me", headers=owner_headers).status_code == 200

        listed = client.get(f"{API}/auth/api-keys", headers=_token(owner))

        assert listed.status_code == 200, listed.text
        assert [entry["id"] for entry in listed.json()["keys"]] == [str(owner_key.id)]
        assert "nobody-else-sees" not in listed.text
        assert "Someone else" not in listed.text

    def test_a_key_never_used_lists_no_client(self, client, db_session):
        member = _user(db_session, "unused-key@example.com")
        _key(db_session, member)

        [entry] = client.get(f"{API}/auth/api-keys", headers=_token(member)).json()["keys"]

        assert entry["last_client"] is None
        assert entry["last_used_at"] is None


# --------------------------------------------------------------------------- missions


class TestMissions:
    def test_a_mission_written_with_a_key_names_the_key_and_the_client(self, client, db_session, rbac_on):
        member = _user(db_session, "mission-key@example.com")
        project = _project(db_session, member)
        headers, key = _key(db_session, member)

        created = client.post(f"{API}/missions", json=_mission_payload(project), headers=headers)

        assert created.status_code == 201, created.text
        mission = _fresh(db_session, Mission, created.json()["id"])
        assert _writer(mission) == ("key", key.id, KEY_NAME, PACKAGE)

    def test_a_mission_written_with_a_token_names_no_key(self, client, db_session, rbac_on):
        member = _user(db_session, "mission-token@example.com")
        project = _project(db_session, member)

        created = client.post(f"{API}/missions", json=_mission_payload(project), headers=_token(member))

        assert created.status_code == 201, created.text
        mission = _fresh(db_session, Mission, created.json()["id"])
        assert _writer(mission) == ("token", None, None, BROWSER)

    def test_a_package_set_up_with_a_token_is_told_apart_by_its_client(self, client, db_session, rbac_on):
        member = _user(db_session, "package-token@example.com")
        project = _project(db_session, member)

        created = client.post(
            f"{API}/missions", json=_mission_payload(project), headers=_token(member, PACKAGE),
        )

        assert created.status_code == 201, created.text
        assert _writer(_fresh(db_session, Mission, created.json()["id"])) == ("token", None, None, PACKAGE)

    def test_a_caller_that_names_no_client_is_still_recorded(self, client, db_session, rbac_on):
        member = _user(db_session, "no-client@example.com")
        project = _project(db_session, member)
        headers, key = _key(db_session, member, client_name="")

        created = client.post(f"{API}/missions", json=_mission_payload(project), headers=headers)

        assert created.status_code == 201, created.text
        assert _writer(_fresh(db_session, Mission, created.json()["id"])) == ("key", key.id, KEY_NAME, None)

    def test_create_and_submit_records_the_writer(self, client, db_session, rbac_on):
        member = _user(db_session, "create-submit@example.com")
        project = _project(db_session, member)
        headers, key = _key(db_session, member)
        payload = _mission_payload(project)

        created = client.post(f"{API}/missions/create-and-submit", json=payload, headers=headers)

        assert created.status_code == 201, created.text
        mission = db_session.query(Mission).filter(Mission.mission_id == payload["mission_id"]).one()
        assert _writer(mission) == ("key", key.id, KEY_NAME, PACKAGE)

    def test_the_caller_cannot_write_the_record_itself(self, client, db_session, rbac_on):
        """The four values are set by the server. A body that names them changes nothing."""
        member = _user(db_session, "forger@example.com")
        project = _project(db_session, member)
        forged = {
            "writer_kind": "server",
            "writer_key_id": str(uuid4()),
            "writer_key_name": "Somebody else's key",
            "writer_client": "forged/1.0",
        }

        created = client.post(
            f"{API}/missions", json=_mission_payload(project, **forged), headers=_token(member),
        )

        assert created.status_code == 201, created.text
        assert _writer(_fresh(db_session, Mission, created.json()["id"])) == ("token", None, None, BROWSER)
        assert not set(created.json()) & set(WRITER_COLUMNS)

    def test_an_update_cannot_rewrite_the_record(self, client, db_session, rbac_on):
        member = _user(db_session, "rewriter@example.com")
        project = _project(db_session, member)
        headers, key = _key(db_session, member)
        created = client.post(f"{API}/missions", json=_mission_payload(project), headers=headers)
        assert created.status_code == 201, created.text

        updated = client.patch(
            f"{API}/missions/{created.json()['id']}",
            json={
                "title": "Renamed by somebody else",
                "writer_kind": "server", "writer_key_id": None,
                "writer_key_name": "Somebody else's key", "writer_client": "forged/1.0",
            },
            headers=_token(member),
        )

        assert updated.status_code == 200, updated.text
        mission = _fresh(db_session, Mission, created.json()["id"])
        assert mission.title == "Renamed by somebody else"
        assert _writer(mission) == ("key", key.id, KEY_NAME, PACKAGE)

    def test_reading_a_mission_does_not_serve_the_record(self, client, db_session, rbac_on):
        member = _user(db_session, "reader@example.com")
        project = _project(db_session, member)
        headers, _ = _key(db_session, member)
        created = client.post(f"{API}/missions", json=_mission_payload(project), headers=headers)

        read = client.get(f"{API}/missions/{created.json()['id']}", headers=headers)

        assert read.status_code == 200, read.text
        assert not set(read.json()) & set(WRITER_COLUMNS)


class TestMissionAuthor:
    """`created_by` is filled from the signed-in caller when the caller names nobody."""

    def test_it_is_the_callers_display_name_when_none_is_sent(self, client, db_session, rbac_on):
        member = _user(db_session, "ada.lovelace@example.com")
        project = _project(db_session, member)

        created = client.post(f"{API}/missions", json=_mission_payload(project), headers=_token(member))

        assert created.status_code == 201, created.text
        assert created.json()["created_by"] == "ada.lovelace"
        assert _fresh(db_session, Mission, created.json()["id"]).created_by == "ada.lovelace"

    def test_a_name_the_caller_sends_is_kept(self, client, db_session, rbac_on):
        member = _user(db_session, "grace.hopper@example.com")
        project = _project(db_session, member)
        headers, _ = _key(db_session, member)

        created = client.post(
            f"{API}/missions", json=_mission_payload(project, created_by="nightly-research-agent"), headers=headers,
        )

        assert created.status_code == 201, created.text
        assert created.json()["created_by"] == "nightly-research-agent"

    @pytest.mark.parametrize("sent", ["", "   "])
    def test_an_empty_name_counts_as_none(self, client, db_session, rbac_on, sent):
        member = _user(db_session, "blank.author@example.com")
        project = _project(db_session, member)

        created = client.post(
            f"{API}/missions", json=_mission_payload(project, created_by=sent), headers=_token(member),
        )

        assert created.status_code == 201, created.text
        assert created.json()["created_by"] == "blank.author"

    def test_create_and_submit_fills_it_too(self, client, db_session, rbac_on):
        member = _user(db_session, "submitter@example.com")
        project = _project(db_session, member)
        payload = _mission_payload(project)

        created = client.post(f"{API}/missions/create-and-submit", json=payload, headers=_token(member))

        assert created.status_code == 201, created.text
        mission = db_session.query(Mission).filter(Mission.mission_id == payload["mission_id"]).one()
        assert mission.created_by == "submitter"

    def test_spaces_around_the_display_name_are_not_kept(self, client, db_session, rbac_on):
        member = _user(db_session, "spaced@example.com")
        member.display_name = "  Spaced Name  "
        db_session.commit()

        created = client.post(
            f"{API}/missions", json=_mission_payload(_project(db_session, member)), headers=_token(member)
        )

        assert created.status_code == 201, created.text
        assert created.json()["created_by"] == "Spaced Name"

    def test_a_display_name_longer_than_the_column_is_cut_to_fit(self, client, db_session, rbac_on):
        member = _user(db_session, "long@example.com")
        member.display_name = "N" * 180
        db_session.commit()
        project = _project(db_session, member)

        created = client.post(f"{API}/missions", json=_mission_payload(project), headers=_token(member))

        assert created.status_code == 201, created.text
        assert created.json()["created_by"] == "N" * 100


# --------------------------------------------------------------------------- the ledger


def _capture(client, headers, project, entries, *, session_key="who-session"):
    return client.post(
        f"{API}/evidence/capture",
        json={"project_id": str(project.id), "session_key": session_key, "entries": entries},
        headers=headers,
    )


_ENTRIES = [
    {"claim": "The first finding.", "source_url": "https://example.test/one", "disposition": "supporting"},
    {"claim": "The second finding.", "source_url": "https://example.test/two", "disposition": "contradicting"},
]


class TestLedger:
    def test_every_entry_of_a_batch_written_with_a_key_names_it(self, client, db_session, rbac_on):
        member = _user(db_session, "ledger-key@example.com")
        project = _project(db_session, member)
        headers, key = _key(db_session, member)

        captured = _capture(client, headers, project, _ENTRIES)

        assert captured.status_code == 201, captured.text
        entries = db_session.query(LedgerEntry).filter(LedgerEntry.project_id == project.id).all()
        assert len(entries) == 2
        assert {_writer(entry) for entry in entries} == {("key", key.id, KEY_NAME, PACKAGE)}

    def test_a_batch_written_with_a_token_names_no_key(self, client, db_session, rbac_on):
        member = _user(db_session, "ledger-token@example.com")
        project = _project(db_session, member)

        captured = _capture(client, _token(member), project, _ENTRIES)

        assert captured.status_code == 201, captured.text
        entries = db_session.query(LedgerEntry).filter(LedgerEntry.project_id == project.id).all()
        assert {_writer(entry) for entry in entries} == {("token", None, None, BROWSER)}

    def test_the_capture_answer_does_not_serve_the_record(self, client, db_session, rbac_on):
        member = _user(db_session, "ledger-answer@example.com")
        project = _project(db_session, member)
        headers, _ = _key(db_session, member)

        captured = _capture(client, headers, project, _ENTRIES)

        assert captured.status_code == 201, captured.text
        for entry in captured.json()["entries"]:
            assert not set(entry) & set(WRITER_COLUMNS)


# --------------------------------------------------------------------------- a revoked key


class TestARevokedKey:
    def test_a_row_keeps_the_key_it_was_written_with_after_the_key_is_revoked(self, client, db_session, rbac_on):
        member = _user(db_session, "revoker@example.com")
        project = _project(db_session, member)
        made = client.post(f"{API}/auth/api-keys", json={"name": KEY_NAME}, headers=_token(member))
        assert made.status_code == 201, made.text
        key_id, plain = made.json()["id"], made.json()["key"]
        headers = {"X-API-Key": plain, "User-Agent": PACKAGE}
        mission = client.post(f"{API}/missions", json=_mission_payload(project), headers=headers)
        assert mission.status_code == 201, mission.text
        assert _capture(client, headers, project, _ENTRIES).status_code == 201

        revoked = client.delete(f"{API}/auth/api-keys/{key_id}", headers=_token(member))

        assert revoked.status_code == 200, revoked.text
        db_session.expire_all()
        assert db_session.query(APIKey).filter(APIKey.id == key_id).count() == 0
        assert client.get(f"{API}/auth/me", headers=headers).status_code == 401
        kept = db_session.get(Mission, mission.json()["id"])
        assert (kept.writer_kind, str(kept.writer_key_id), kept.writer_key_name, kept.writer_client) == (
            "key", key_id, KEY_NAME, PACKAGE,
        )
        entries = db_session.query(LedgerEntry).filter(LedgerEntry.project_id == project.id).all()
        assert {(entry.writer_kind, str(entry.writer_key_id), entry.writer_key_name) for entry in entries} == {
            ("key", key_id, KEY_NAME),
        }

    def test_a_key_renamed_later_does_not_change_what_older_rows_say(self, client, db_session, rbac_on):
        member = _user(db_session, "renamer@example.com")
        project = _project(db_session, member)
        headers, key = _key(db_session, member)
        first = client.post(f"{API}/missions", json=_mission_payload(project), headers=headers)
        key.name = "Renamed key"
        db_session.commit()

        second = client.post(f"{API}/missions", json=_mission_payload(project), headers=headers)

        assert _fresh(db_session, Mission, first.json()["id"]).writer_key_name == KEY_NAME
        assert _fresh(db_session, Mission, second.json()["id"]).writer_key_name == "Renamed key"

    @pytest.mark.parametrize("table", WRITTEN_TABLES)
    def test_no_written_table_points_at_the_key_table(self, table):
        """A foreign key would either block revoking a key or wipe the record of it."""
        columns = Base.metadata.tables[table].c
        for name in WRITER_COLUMNS:
            assert name in columns, f"{table} has no {name}"
            assert columns[name].nullable, f"{table}.{name} must allow rows written before it existed"
            assert not columns[name].foreign_keys, f"{table}.{name} must not be a foreign key"
        referred = {key.column.table.name for key in Base.metadata.tables[table].foreign_keys}
        assert "api_keys" not in referred


# --------------------------------------------------------------------------- the other ways a mission is made


def _seed_user(db) -> User:
    from tests.conftest import get_seed_user_email

    return db.query(User).filter(User.email == get_seed_user_email()).one()


class TestOtherMissionRoutes:
    def test_a_mission_imported_from_yaml_names_its_caller(self, client, db_session, project):
        seed = _seed_user(db_session)
        headers, key = _key(db_session, seed)

        imported = client.post(
            f"{API}/missions/import",
            json={"project_id": str(project.id), "yaml_text": MISSION_YAML, "promote_to_complete": False},
            headers=headers,
        )

        assert imported.status_code == 201, imported.text
        mission = db_session.query(Mission).filter(Mission.mission_id == "WHO-import").one()
        assert _writer(mission) == ("key", key.id, KEY_NAME, PACKAGE)
        assert mission.created_by == seed.display_name

    def test_a_mission_ingested_from_deepsearch_names_its_caller(
        self, client, db_session, project, auth_headers, tmp_path, monkeypatch
    ):
        from unittest.mock import MagicMock

        from app.api.v1 import deepsearch as deepsearch_module
        from app.services.evidence_auto_linking import EvidenceAutoLinkingService

        chunk = ingest_seed_documents(db_session, project.id)
        embeddings = MagicMock()
        embeddings.generate_embedding.return_value = [0.1] * 3072
        vectors = MagicMock()
        vectors.search_chunks.return_value = [
            {"chunk_id": str(chunk.id), "document_id": str(chunk.document_id),
             "project_id": str(project.id), "content": chunk.content, "score": 0.95}
        ]
        monkeypatch.setattr(
            deepsearch_module,
            "_auto_linker",
            EvidenceAutoLinkingService(
                telemetry_path=tmp_path / "ingest.jsonl", embedding_service=embeddings, qdrant_service=vectors,
            ),
        )

        ingested = client.post(
            f"{API}/deepsearch/ingest",
            json={"project_id": str(project.id), "mission": ingest_mission_request()},
            headers={**auth_headers, "User-Agent": PACKAGE},
        )

        assert ingested.status_code == 201, ingested.text
        mission = _fresh(db_session, Mission, ingested.json()["mission_uuid"])
        assert _writer(mission) == ("token", None, None, PACKAGE)
        assert mission.created_by == _seed_user(db_session).display_name

    def test_the_dormant_python_server_records_no_writer(self, db_session, project, monkeypatch):
        """It has no signed-in caller to name, so the record stays empty, never a guess."""
        import asyncio

        from app.mcp_server.tools import missions as python_server

        monkeypatch.setattr(python_server, "get_db", lambda: iter([db_session]))

        asyncio.run(python_server.handle_create_mission({
            "mission_id": "WHO-PY", "title": "From the Python server", "objective": "Record no writer",
            "success_criteria": ["One draft"], "project_id": str(project.id),
        }))

        mission = db_session.query(Mission).filter(Mission.mission_id == "WHO-PY").one()
        assert _writer(mission) == (None, None, None, None)
        assert mission.created_by == "mcp-tool"


MISSION_YAML = """
mission_id: WHO-import
title: Imported for attribution
research_statement:
  topic: YAML
  objective: Exercise import endpoint
  scope: Backend
key_questions:
  - question: How to import?
    status: answered
    answer: Submit YAML payload
synthesis:
  key_insights:
    - import works and emits telemetry.
  recommendations:
    - Watch the new quality gate endpoint.
  next_steps:
    - Hook UI widgets to the endpoint.
evidence:
  - evidence_id: EV-API
    source: docs
    summary: Example
    chunk_id: 00000000-0000-0000-0000-000000000003
quality_checkpoints:
  - gate: research_statement
    status: pass
  - gate: evidence_links
    status: pass
  - gate: synthesis_quality
    status: pass
  - gate: traceability
    status: pass
  - gate: contradictions_resolved
    status: pass
""".strip()


# --------------------------------------------------------------------------- reports


class TestReports:
    def test_a_report_written_through_the_reports_route_names_its_caller(self, client, db_session):
        from app.api.v1.reports import get_report_service_factory
        from app.services.report_service import ReportService

        headers, key = _key(db_session, _seed_user(db_session))
        project = reports_project(db_session)
        document = reports_document(db_session, project.id)
        chunk = reports_chunk(db_session, document.id, 0, "A finding worth a report.")
        service = ReportService(synthesis_service=MockSynthesisService())
        app.dependency_overrides[get_report_service_factory] = lambda: (lambda: service)
        try:
            created = client.post(
                f"{API}/reports",
                json={"title": "Attributed", "chunk_ids": [str(chunk.id)], "project_id": str(project.id)},
                headers=headers,
            )
        finally:
            app.dependency_overrides.pop(get_report_service_factory, None)

        assert created.status_code == 201, created.text
        report = _fresh(db_session, Report, created.json()["id"])
        assert _writer(report) == ("key", key.id, KEY_NAME, PACKAGE)
        assert not set(created.json()) & set(WRITER_COLUMNS)

    def test_a_report_saved_from_a_synthesis_names_its_caller(self, client, db_session, auth_headers):
        from unittest.mock import MagicMock, patch

        project = reports_project(db_session)
        document = reports_document(db_session, project.id)
        chunk = reports_chunk(db_session, document.id, 0, "First finding.")
        reply = MagicMock()
        reply.choices = [MagicMock(message=MagicMock(content="A saved synthesis [1]."))]
        reply.usage = MagicMock(prompt_tokens=10, completion_tokens=5, total_tokens=15)
        with patch("app.services.synthesis.OpenAI") as openai:
            openai.return_value.chat.completions.create.return_value = reply
            saved = client.post(
                f"{API}/synthesize",
                json={"chunk_ids": [str(chunk.id)], "save_as_report": True, "report_title": "Saved"},
                headers={**auth_headers, "User-Agent": BROWSER},
            )

        assert saved.status_code == 200, saved.text
        report = _fresh(db_session, Report, saved.json()["report_id"])
        assert _writer(report) == ("token", None, None, BROWSER)

    def test_a_brief_promoted_from_the_ledger_names_its_caller(self, client, db_session, rbac_on):
        member = _user(db_session, "brief@example.com")
        project = _project(db_session, member)
        headers, key = _key(db_session, member)
        assert _capture(client, headers, project, _ENTRIES, session_key="brief-session").status_code == 201

        promoted = client.post(
            f"{API}/evidence/promote",
            json={"project_id": str(project.id), "session_key": "brief-session", "title": "Brief", "target": "report"},
            headers=headers,
        )

        assert promoted.status_code == 201, promoted.text
        report = _fresh(db_session, Report, promoted.json()["report_id"])
        assert report.origin == "agent_brief"
        assert _writer(report) == ("key", key.id, KEY_NAME, PACKAGE)
        assert not any("writer" in name for name in promoted.json())

    def test_the_copy_the_server_writes_for_a_mission_is_the_servers(self, db_session, project):
        from app.services.auto_report import create_report_from_protocol

        run = home_mission(db_session, "completed", project_id=project.id)
        db_session.commit()

        report = create_report_from_protocol(db_session, run, {"synthesis": "What the research found."})

        assert _writer(_fresh(db_session, Report, report.id)) == ("server", None, None, None)

    def test_completing_a_mission_with_a_key_still_leaves_the_copy_the_servers(self, client, db_session, project):
        """The caller asked for the mission to be marked complete, not for a report."""
        headers, _ = _key(db_session, _seed_user(db_session))
        run = home_mission(db_session, "in_progress", project_id=project.id)
        db_session.commit()

        updated = client.patch(
            f"{API}/missions/{run.id}",
            json={"status": "completed", "result_protocol": {"synthesis": "What the research found."}},
            headers=headers,
        )

        assert updated.status_code == 200, updated.text
        run = _fresh(db_session, Mission, run.id)
        assert run.result_report_id is not None
        assert _writer(_fresh(db_session, Report, run.result_report_id)) == ("server", None, None, None)


# --------------------------------------------------------------------------- documents


class _Ingestion:
    def process_document(self, **kwargs):
        return {"status": "completed"}


class _Recorder:
    def record(self, *args, **kwargs):
        return None


class TestDocuments:
    def test_an_uploaded_document_names_its_caller(self, client, db_session, project, monkeypatch, tmp_path):
        from app.api.v1 import documents as documents_route

        monkeypatch.setattr(documents_route, "UPLOAD_DIR", tmp_path)
        headers, key = _key(db_session, _seed_user(db_session))

        uploaded = client.post(
            f"{API}/documents/upload",
            params={"project_id": str(project.id)},
            files={"file": ("source.txt", b"Primary research source.", "text/plain")},
            headers=headers,
        )

        assert uploaded.status_code == 200, uploaded.text
        document = _fresh(db_session, Document, uploaded.json()["id"])
        assert _writer(document) == ("key", key.id, KEY_NAME, PACKAGE)
        assert not set(uploaded.json()) & set(WRITER_COLUMNS)

    def test_a_registered_document_names_its_caller(self, client, db_session, project, monkeypatch, tmp_path):
        monkeypatch.setattr(settings, "onboarding_ingest_root", str(tmp_path))
        note = tmp_path / "note.md"
        note.write_text("# Title\n\nContent for the pipeline.")
        headers, key = _key(db_session, _seed_user(db_session))

        registered = client.post(
            f"{API}/documents",
            json={
                "project_id": str(project.id), "name": "Research note", "file_path": str(note),
                "file_type": "notes", "mime_type": "text/markdown", "validation_status": "pending",
            },
            headers={**headers, "Idempotency-Key": "who-document-1"},
        )

        assert registered.status_code == 201, registered.text
        document = _fresh(db_session, Document, registered.json()["id"])
        assert _writer(document) == ("key", key.id, KEY_NAME, PACKAGE)

    def test_a_registered_document_cannot_name_its_own_writer(self, client, db_session, project, monkeypatch, tmp_path):
        monkeypatch.setattr(settings, "onboarding_ingest_root", str(tmp_path))
        note = tmp_path / "forged.md"
        note.write_text("# Title\n\nContent.")

        registered = client.post(
            f"{API}/documents",
            json={
                "project_id": str(project.id), "name": "Forged", "file_path": str(note),
                "file_type": "notes", "mime_type": "text/markdown", "validation_status": "pending",
                "writer_kind": "server", "writer_key_name": "Somebody else's key", "writer_client": "forged/1.0",
            },
            headers={**_token(_seed_user(db_session)), "Idempotency-Key": "who-document-2"},
        )

        assert registered.status_code == 201, registered.text
        document = _fresh(db_session, Document, registered.json()["id"])
        assert _writer(document) == ("token", None, None, BROWSER)

    def test_an_update_cannot_rewrite_a_documents_record(self, client, db_session, project, monkeypatch, tmp_path):
        monkeypatch.setattr(settings, "onboarding_ingest_root", str(tmp_path))
        note = tmp_path / "kept.md"
        note.write_text("# Title\n\nContent.")
        headers, key = _key(db_session, _seed_user(db_session))
        registered = client.post(
            f"{API}/documents",
            json={
                "project_id": str(project.id), "name": "Kept", "file_path": str(note),
                "file_type": "notes", "mime_type": "text/markdown", "validation_status": "pending",
            },
            headers={**headers, "Idempotency-Key": "who-document-3"},
        )
        assert registered.status_code == 201, registered.text

        updated = client.patch(
            f"{API}/documents/{registered.json()['id']}",
            json={"name": "Renamed", "writer_kind": "server", "writer_key_name": "Somebody else's key"},
            headers=_token(_seed_user(db_session)),
        )

        assert updated.status_code == 200, updated.text
        document = _fresh(db_session, Document, registered.json()["id"])
        assert document.name == "Renamed"
        assert _writer(document) == ("key", key.id, KEY_NAME, PACKAGE)

    @pytest.mark.parametrize(
        "with_report",
        [True, False, "missing"],
        ids=["from its report", "from its result text", "from its result text when its report is gone"],
    )
    def test_a_document_promoted_from_a_mission_names_its_caller(
        self, client, db_session, project, monkeypatch, with_report
    ):
        import app.services.report_promotion as report_promotion

        monkeypatch.setattr(
            report_promotion, "_service",
            report_promotion.ReportPromotionService(ingestion_service=_Ingestion(), status_recorder=_Recorder()),
        )
        headers, key = _key(db_session, _seed_user(db_session))
        run = home_mission(db_session, "completed", project_id=project.id, result_markdown="# Result\n\nThe text.\n")
        if with_report == "missing":
            run.result_report_id = uuid4()
        elif with_report:
            report = Report(
                title="Research", content="# Shell\n", origin="mission", report_type="markdown",
                status="draft", project_id=project.id,
            )
            db_session.add(report)
            db_session.flush()
            run.result_report_id = report.id
        db_session.commit()

        promoted = client.post(f"{API}/missions/{run.id}/promote-report", headers=headers)

        assert promoted.status_code == 200, promoted.text
        document = _fresh(db_session, Document, promoted.json()["document_id"])
        assert _writer(document) == ("key", key.id, KEY_NAME, PACKAGE)

    def test_a_document_promoted_from_the_ledger_names_its_caller_on_both_rows(self, client, db_session, rbac_on):
        from app.services.evidence_ledger import EvidenceLedgerService, get_evidence_ledger_service
        from app.services.report_promotion import ReportPromotionService

        member = _user(db_session, "ledger-document@example.com")
        project = _project(db_session, member)
        headers, key = _key(db_session, member)
        assert _capture(client, headers, project, _ENTRIES, session_key="document-session").status_code == 201
        service = EvidenceLedgerService(
            promotion_service=ReportPromotionService(ingestion_service=_Ingestion(), status_recorder=_Recorder())
        )
        app.dependency_overrides[get_evidence_ledger_service] = lambda: service
        try:
            promoted = client.post(
                f"{API}/evidence/promote",
                json={
                    "project_id": str(project.id), "session_key": "document-session",
                    "title": "Searchable brief", "target": "document",
                },
                headers=headers,
            )
        finally:
            app.dependency_overrides.pop(get_evidence_ledger_service, None)

        assert promoted.status_code == 201, promoted.text
        expected = ("key", key.id, KEY_NAME, PACKAGE)
        assert _writer(_fresh(db_session, Report, promoted.json()["report_id"])) == expected
        assert _writer(_fresh(db_session, Document, promoted.json()["document_id"])) == expected

    def test_the_result_document_the_server_writes_is_the_servers(self, db_session, project):
        from app.services.auto_ingest import AutoIngestService

        run = home_mission(db_session, "completed", project_id=project.id)
        db_session.commit()

        document = AutoIngestService(ingestion_service=_Ingestion()).auto_ingest_result(
            db=db_session, mission=run, result_markdown="# Result\n\nThe text.\n",
        )

        assert _writer(_fresh(db_session, Document, document.id)) == ("server", None, None, None)


# --------------------------------------------------------------------------- every place a row is made


APP = Path(__file__).resolve().parents[1] / "app"
WRITTEN_MODELS = {
    "Mission": "app.models.mission",
    "LedgerEntry": "app.models.evidence_ledger",
    "Report": "app.models.report",
    "Document": "app.models.document",
}


def _model_names(tree: ast.Module) -> dict[str, str]:
    """The names a file uses for the four models: local name -> model.

    A name comes from an import out of the models package, written in full or relative to
    the file, under its own name or another, or from a plain `other = Model`.
    """
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.level > 0 or (node.module or "").startswith("app.models")):
            for alias in node.names:
                if alias.name in WRITTEN_MODELS:
                    names[alias.asname or alias.name] = alias.name
    own = {node.name for node in tree.body if isinstance(node, ast.ClassDef) and node.name in WRITTEN_MODELS}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name):
            model = names.get(node.value.id) or (node.value.id if node.value.id in own else None)
            if model:
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        names[target.id] = model
    return names


def _names_a_writer(call: ast.Call) -> bool:
    """Whether a construction spreads `written_by(<something>)` into the row.

    `written_by(None)` written out does not count. A row whose writer is not known takes
    that from its caller, so the choice is made where the call is, in sight.
    """
    for keyword in call.keywords:
        value = keyword.value
        if keyword.arg is None and isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
            if value.func.id != "written_by" or len(value.args) != 1 or value.keywords:
                continue
            if isinstance(value.args[0], ast.Constant) and value.args[0].value is None:
                continue
            return True
    return False


def _built_model(call: ast.Call, names: dict[str, str], own: set[str], inside: str | None) -> str | None:
    """The model a call builds, if it builds one of the four: by name, as `module.Model(...)`, or as `cls(...)`."""
    func = call.func
    if isinstance(func, ast.Name):
        if func.id == "cls":
            return inside
        return names.get(func.id) or (func.id if func.id in own else None)
    if isinstance(func, ast.Attribute) and func.attr in WRITTEN_MODELS:
        return func.attr
    return None


def _constructions_in(source: str, path: str) -> list[tuple[str, int, str, bool]]:
    tree = ast.parse(source)
    names = _model_names(tree)
    own = {node.name for node in tree.body if isinstance(node, ast.ClassDef) and node.name in WRITTEN_MODELS}
    # A model's own class methods build it as `cls(...)`.
    inside: dict[ast.Call, str] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name in WRITTEN_MODELS:
            for call in ast.walk(node):
                if isinstance(call, ast.Call):
                    inside[call] = node.name
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        model = _built_model(node, names, own, inside.get(node))
        if model is None:
            continue
        found.append((path, node.lineno, model, _names_a_writer(node)))
    return found


def _constructions() -> list[tuple[str, int, str, bool]]:
    """Every place in the app that builds one of the four rows: file, line, model, and whether it names a writer."""
    found = []
    for path in sorted(APP.rglob("*.py")):
        found.extend(_constructions_in(path.read_text(), str(path.relative_to(APP.parent))))
    return found


class TestTheWriterIsHandedOn:
    """Three functions only pass the writer along. Nothing in the app calls them today, so they are called here."""

    WRITER = Writer(KEY, key_id=uuid4(), key_name="A handed-on key", client=PACKAGE)

    def _payload(self, project):
        from app.schemas.mission import MissionCreate

        return MissionCreate(**_mission_payload(project))

    def test_by_the_mission_repository(self, db_session, project):
        from app.adapters.repositories.sqlalchemy_mission_repo import SQLAlchemyMissionRepository

        mission = SQLAlchemyMissionRepository().create_mission(
            db_session, self._payload(project), writer=self.WRITER, author="An author"
        )

        assert _writer(_fresh(db_session, Mission, mission.id)) == ("key", self.WRITER.key_id, "A handed-on key", PACKAGE)
        assert mission.created_by == "An author"

    def test_by_the_protocol_service(self, db_session, project):
        from app.services.mission_protocol_service import MissionProtocolService

        mission = MissionProtocolService().create_mission(
            db_session, self._payload(project), writer=self.WRITER, author="An author"
        )

        assert _writer(_fresh(db_session, Mission, mission.id)) == ("key", self.WRITER.key_id, "A handed-on key", PACKAGE)
        assert mission.created_by == "An author"

    def test_by_the_promotion_shortcut(self, db_session, project, monkeypatch):
        import app.services.report_promotion as report_promotion

        monkeypatch.setattr(
            report_promotion, "_service",
            report_promotion.ReportPromotionService(ingestion_service=_Ingestion(), status_recorder=_Recorder()),
        )
        run = home_mission(db_session, "completed", project_id=project.id, result_markdown="# Result\n\nThe text.\n")
        report = Report(
            title="Research", content="# Shell\n", origin="mission", report_type="markdown",
            status="draft", project_id=project.id,
        )
        db_session.add(report)
        db_session.commit()

        document = report_promotion.promote_mission_report(db_session, run, report, writer=self.WRITER)

        assert _writer(_fresh(db_session, Document, document.id)) == (
            "key", self.WRITER.key_id, "A handed-on key", PACKAGE,
        )


class TestTheModelsOwnConstructor:
    PROTOCOL = {"mission_id": "WHO-proto", "title": "t", "objective": "o", "success_criteria": ["c"]}

    def test_it_records_the_writer_it_is_given(self):
        writer = Writer(KEY, key_id=uuid4(), key_name="a key", client=PACKAGE)
        mission = Mission.from_mission_protocol(self.PROTOCOL, writer=writer)
        assert _writer(mission) == ("key", writer.key_id, "a key", PACKAGE)

    def test_it_cannot_be_called_without_saying_who_wrote_the_row(self):
        with pytest.raises(TypeError, match="writer"):
            Mission.from_mission_protocol(self.PROTOCOL)

    def test_an_unknown_writer_leaves_the_record_empty(self):
        assert _writer(Mission.from_mission_protocol(self.PROTOCOL, writer=None)) == (None, None, None, None)


class TestEveryPlaceARowIsMade:
    def test_the_sweep_sees_the_places_it_is_meant_to(self):
        """If this count drops, the sweep below has gone blind, not the code tidy."""
        by_model: dict[str, int] = {}
        for _, _, model, _ in _constructions():
            by_model[model] = by_model.get(model, 0) + 1
        assert by_model == {"Mission": 2, "LedgerEntry": 2, "Report": 5, "Document": 5}

    def test_the_sweep_sees_every_way_of_writing_a_construction(self):
        """By name, under another name, through a module, from a relative import, and from the model's own class method."""
        source = textwrap.dedent(
            """
            from app.core.attribution import written_by
            from app import models
            from app.models.document import Document as Doc
            from app.models.report import Report
            from ..models.evidence_ledger import LedgerEntry as Entry

            class Mission:
                @classmethod
                def from_somewhere(cls, title):
                    return cls(title=title)

                @classmethod
                def with_its_writer(cls, title, writer):
                    return cls(title=title, **written_by(writer))

            def build(writer):
                Report(title="a")
                Doc(name="b", **written_by(writer))
                models.LedgerEntry(claim="c")
                models.evidence_ledger.LedgerEntry(claim="d", **written_by(writer))
                Entry(claim="e")
                row = Report
                row(title="f", **written_by(SERVER_WRITER))
                Doc(name="g", **written_by(None))
                Doc(name="h", **other(writer))
                Unrelated(title="i")
            """
        )
        assert sorted((model, named) for _, _, model, named in _constructions_in(source, "example.py")) == [
            ("Document", False),  # written_by(None), written out
            ("Document", False),  # some other function's values
            ("Document", True),
            ("LedgerEntry", False),  # through the module
            ("LedgerEntry", False),  # from a relative import, under another name
            ("LedgerEntry", True),
            ("Mission", False),  # cls(...) in a class method
            ("Mission", True),
            ("Report", False),
            ("Report", True),  # through a second name for the model
        ]

    def test_no_row_is_added_around_the_models(self):
        """An insert that names the table, or a bulk insert, would build a row the sweep cannot see."""
        in_sql = re.compile(r"INSERT\s+INTO\s+(?:missions|ledger_entries|reports|documents)\b", re.IGNORECASE)
        in_python = re.compile(
            r"\binsert\(\s*(?:Mission|LedgerEntry|Report|Document)\b"
            r"|\b(?:Mission|LedgerEntry|Report|Document)\.__table__\.insert\b"
            r"|\bbulk_insert_mappings\b|\bbulk_save_objects\b"
        )
        found = sorted(
            f"{path.relative_to(APP.parent)}:{number}"
            for path in APP.rglob("*.py")
            for number, line in enumerate(path.read_text().splitlines(), start=1)
            if in_sql.search(line) or in_python.search(line)
        )
        assert found == []

    def test_every_new_row_is_built_with_its_writer(self):
        """A new place that builds one of these rows has to say who wrote it, or say that nobody knows."""
        missing = [f"{path}:{line} {model}" for path, line, model, named in _constructions() if not named]
        assert missing == []

    def test_nothing_but_the_record_itself_touches_the_four_columns(self):
        """They are written once, through `written_by`, and read in one place, to count.

        The usage review reads them to tell which evidence sessions an agent began.
        Nothing else reads them: least of all an access check. A new reader has to be
        named here, with what it reads them for.
        """
        written_by = {"app/core/attribution.py", "app/models/mixins.py"}
        read_to_count = {"app/services/usage_review.py"}
        touching = sorted(
            str(path.relative_to(APP.parent))
            for path in APP.rglob("*.py")
            if any(column in path.read_text() for column in WRITER_COLUMNS)
        )
        assert set(touching) == written_by | read_to_count

    def test_the_one_reader_decides_nothing_about_access(self):
        """The usage review counts. It holds no access rule, and no access rule reaches for it."""
        reader = (APP / "services" / "usage_review.py").read_text()
        for access_code in ("authorize_or_403", "accessible_filter", "can_access", "require_", "HTTPException"):
            assert access_code not in reader, access_code
        importing = sorted(
            str(path.relative_to(APP.parent))
            for path in APP.rglob("*.py")
            if "usage_review" in path.read_text() and path.name != "usage_review.py"
        )
        assert importing == ["app/api/v1/admin.py"]
