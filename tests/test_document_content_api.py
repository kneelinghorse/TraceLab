"""DOCV-1: GET /documents/{id}/content and the slim, link-bearing document read."""

from __future__ import annotations

import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import ROLE_MEMBER, create_access_token
from app.main import app
from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.mission import Mission
from app.models.project import Project
from app.models.report import Report
from app.models.user import User
from app.models.workspace import Workspace

API = "/api/v1/documents"
_HASH = "placeholder-not-a-real-hash"


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def rbac_on(monkeypatch):
    monkeypatch.setattr(settings, "rbac_enabled", True)


def _user(db, role: str = ROLE_MEMBER) -> User:
    user = User(email=f"{uuid.uuid4()}@example.test", display_name="Reader", password_hash=_HASH, role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _bearer(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}


def _project(db, owner: User | None = None, workspace: Workspace | None = None) -> Project:
    project = Project(
        name="Content project",
        owner_id=owner.id if owner else None,
        workspace_id=workspace.id if workspace else None,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _document(db, project: Project, **fields) -> Document:
    document = Document(project_id=project.id, name="notes.txt", mime_type="text/plain", **fields)
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def _mission(db, project: Project, owner: User | None = None) -> Mission:
    mission = Mission(
        project_id=project.id,
        mission_id=f"DOCV-{uuid.uuid4().hex[:8]}",
        title="Source mission",
        objective="Produce a report",
        success_criteria=["A report exists"],
        owner_id=owner.id if owner else None,
    )
    db.add(mission)
    db.commit()
    db.refresh(mission)
    return mission


def _report(db, project: Project, owner: User | None = None, title: str = "Source report") -> Report:
    report = Report(project_id=project.id, title=title, content="# Findings", owner_id=owner.id if owner else None)
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def test_content_requires_authentication(client, db_session):
    document = _document(db_session, _project(db_session), content="private")
    assert client.get(f"{API}/{document.id}/content").status_code == 401


def test_content_returns_404_for_unknown_and_deleted_documents(client, db_session, auth_headers):
    assert client.get(f"{API}/{uuid.uuid4()}/content", headers=auth_headers).status_code == 404
    document = _document(db_session, _project(db_session), content="gone")
    document.deleted_at = datetime.utcnow()
    db_session.commit()
    assert client.get(f"{API}/{document.id}/content", headers=auth_headers).status_code == 404


def test_content_is_forbidden_outside_the_callers_projects(client, db_session, rbac_on):
    outsider = _user(db_session)
    space = Workspace(name="Someone else's space")
    db_session.add(space)
    db_session.commit()
    project = _project(db_session, owner=None, workspace=space)
    document = _document(db_session, project, content="not yours")
    assert client.get(f"{API}/{document.id}/content", headers=_bearer(outsider)).status_code == 403
    assert client.get(f"{API}/{document.id}", headers=_bearer(outsider)).status_code == 403


def test_content_returns_the_full_text_without_raw_bytes(client, db_session, auth_headers):
    project = _project(db_session)
    text = "Line one.\n\nLine two is longer than any preview would show. " * 40
    document = _document(db_session, project, content=text, raw_content=b"\x00binary")
    response = client.get(f"{API}/{document.id}/content", headers=auth_headers)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload == {
        "id": str(document.id),
        "name": "notes.txt",
        "mime_type": "text/plain",
        "source_origin": "upload",
        "content": text,
        "links": [],
        "total_characters": len(text),
        "offset": 0,
        "next_offset": None,
    }


def test_content_serves_markdown_documents_with_their_mime_type(client, db_session, auth_headers):
    project = _project(db_session)
    document = Document(
        project_id=project.id,
        name="synthesis.md",
        mime_type="text/markdown",
        source_origin="synthesized",
        content="# Heading\n\n- bullet",
    )
    db_session.add(document)
    db_session.commit()
    payload = client.get(f"{API}/{document.id}/content", headers=auth_headers).json()
    assert payload["mime_type"] == "text/markdown"
    assert payload["source_origin"] == "synthesized"
    assert payload["content"] == "# Heading\n\n- bullet"


def test_content_is_null_when_nothing_was_extracted(client, db_session, auth_headers):
    document = _document(db_session, _project(db_session), content=None)
    payload = client.get(f"{API}/{document.id}/content", headers=auth_headers).json()
    assert payload["content"] is None


# ---------------------------------------------------------------------------
# Reading the stored text in windows: ?offset= and ?limit=, both in characters
# ---------------------------------------------------------------------------


def _read_in_windows(client, headers, document_id, limit: int) -> list[dict]:
    """Read a document window by window, each starting where the last said the next starts."""
    windows, offset = [], 0
    while offset is not None:
        response = client.get(f"{API}/{document_id}/content", params={"offset": offset, "limit": limit}, headers=headers)
        assert response.status_code == 200, response.text
        windows.append(response.json())
        offset = windows[-1]["next_offset"]
        assert len(windows) < 5000, "next_offset must move forward"
    return windows


def test_windows_join_back_into_the_stored_text_exactly(client, db_session, auth_headers):
    text = "".join(f"Sentence {n} says something no other sentence says. " for n in range(1, 400))
    document = _document(db_session, _project(db_session), content=text)

    windows = _read_in_windows(client, auth_headers, document.id, 1000)

    assert "".join(w["content"] for w in windows) == text
    assert [w["offset"] for w in windows] == list(range(0, len(text), 1000))
    assert all(len(w["content"]) == 1000 for w in windows[:-1])
    assert all(w["total_characters"] == len(text) for w in windows)
    assert windows[-1]["next_offset"] is None
    # Nothing is stored twice where two windows meet: a passage appears as often as in the source.
    joined = "".join(w["content"] for w in windows)
    for start in range(0, len(text) - 200, 137):
        passage = text[start:start + 200]
        assert joined.count(passage) == text.count(passage)


def test_a_window_is_measured_in_characters_not_bytes(client, db_session, auth_headers):
    text = "é🙂字" * 40 + "\n"
    document = _document(db_session, _project(db_session), content=text)
    windows = _read_in_windows(client, auth_headers, document.id, 7)
    assert "".join(w["content"] for w in windows) == text
    assert all(len(w["content"]) == 7 for w in windows[:-1])
    assert windows[0]["total_characters"] == len(text) == 121


def test_an_offset_without_a_limit_returns_the_rest(client, db_session, auth_headers):
    text = "0123456789" * 30
    document = _document(db_session, _project(db_session), content=text)
    payload = client.get(f"{API}/{document.id}/content", params={"offset": 25}, headers=auth_headers).json()
    assert payload["content"] == text[25:]
    assert payload["offset"] == 25 and payload["next_offset"] is None and payload["total_characters"] == 300


def test_a_limit_without_an_offset_returns_the_start(client, db_session, auth_headers):
    text = "0123456789" * 30
    document = _document(db_session, _project(db_session), content=text)
    payload = client.get(f"{API}/{document.id}/content", params={"limit": 25}, headers=auth_headers).json()
    assert payload["content"] == text[:25]
    assert payload["offset"] == 0 and payload["next_offset"] == 25


@pytest.mark.parametrize("offset", [300, 301, 10_000])
def test_an_offset_at_or_past_the_end_returns_no_text(client, db_session, auth_headers, offset):
    document = _document(db_session, _project(db_session), content="0123456789" * 30)
    payload = client.get(f"{API}/{document.id}/content", params={"offset": offset, "limit": 50}, headers=auth_headers).json()
    assert payload["content"] == "" and payload["next_offset"] is None and payload["total_characters"] == 300


def test_a_window_that_ends_exactly_at_the_end_is_the_last(client, db_session, auth_headers):
    document = _document(db_session, _project(db_session), content="0123456789" * 30)
    payload = client.get(f"{API}/{document.id}/content", params={"offset": 250, "limit": 50}, headers=auth_headers).json()
    assert payload["content"] == "0123456789" * 5 and payload["next_offset"] is None


@pytest.mark.parametrize("params", [{"offset": -1}, {"limit": 0}, {"limit": -5}, {"offset": "ten"}, {"limit": "all"}])
def test_bad_window_arguments_are_refused(client, db_session, auth_headers, params):
    document = _document(db_session, _project(db_session), content="text")
    assert client.get(f"{API}/{document.id}/content", params=params, headers=auth_headers).status_code == 422


LARGEST = 2**53 - 1  # the largest whole number a JavaScript caller can hold exactly


@pytest.mark.parametrize("params", [
    {"offset": LARGEST + 1}, {"limit": LARGEST + 1}, {"offset": "9" * 400}, {"limit": "9" * 400},
])
def test_a_number_too_large_for_a_javascript_caller_is_refused(client, db_session, auth_headers, params):
    """Such a number would be echoed back as an offset the caller cannot read correctly."""
    document = _document(db_session, _project(db_session), content="x" * 300)
    assert client.get(f"{API}/{document.id}/content", params=params, headers=auth_headers).status_code == 422


def test_the_largest_exact_number_is_accepted_and_answers_like_any_offset_past_the_end(client, db_session, auth_headers):
    document = _document(db_session, _project(db_session), content="x" * 300)
    body = client.get(f"{API}/{document.id}/content", params={"offset": LARGEST, "limit": LARGEST}, headers=auth_headers)
    assert body.status_code == 200, body.text
    assert (body.json()["content"], body.json()["offset"], body.json()["next_offset"], body.json()["total_characters"]) == ("", LARGEST, None, 300)


def test_a_limit_larger_than_the_text_returns_all_of_it(client, db_session, auth_headers):
    document = _document(db_session, _project(db_session), content="0123456789" * 30)
    payload = client.get(f"{API}/{document.id}/content", params={"limit": 10**12}, headers=auth_headers).json()
    assert len(payload["content"]) == 300 and payload["next_offset"] is None


def test_an_empty_text_is_not_the_same_as_no_text(client, db_session, auth_headers):
    document = _document(db_session, _project(db_session), content="")
    payload = client.get(f"{API}/{document.id}/content", params={"limit": 10}, headers=auth_headers).json()
    assert payload["content"] == "" and payload["total_characters"] == 0 and payload["next_offset"] is None


def test_a_document_with_no_text_has_no_windows(client, db_session, auth_headers):
    document = _document(db_session, _project(db_session), content=None)
    payload = client.get(f"{API}/{document.id}/content", params={"offset": 0, "limit": 100}, headers=auth_headers).json()
    assert payload["content"] is None
    assert payload["total_characters"] == 0 and payload["next_offset"] is None


def test_a_window_is_refused_to_a_reader_outside_the_project(client, db_session, rbac_on):
    outsider = _user(db_session)
    space = Workspace(name="Someone else's space")
    db_session.add(space)
    db_session.commit()
    document = _document(db_session, _project(db_session, owner=None, workspace=space), content="zebra crossing")
    response = client.get(f"{API}/{document.id}/content", params={"offset": 0, "limit": 3}, headers=_bearer(outsider))
    assert response.status_code == 403
    assert "zeb" not in response.text


def test_links_include_only_readable_report_and_mission(client, db_session, rbac_on):
    member = _user(db_session)
    project = _project(db_session, owner=member)
    mission = _mission(db_session, project, owner=member)
    report = _report(db_session, project, owner=member)
    hidden = _report(db_session, project, owner=None, title="Hidden report")
    linked = _document(db_session, project, source_report_id=report.id, source_mission_id=mission.id, content="x")
    hidden_doc = _document(db_session, project, source_report_id=hidden.id, content="y")

    payload = client.get(f"{API}/{linked.id}/content", headers=_bearer(member)).json()
    assert payload["links"] == [
        {"kind": "report", "id": str(report.id), "title": "Source report", "href": f"/reports/{report.id}"},
        {"kind": "mission", "id": str(mission.id), "title": "Source mission", "href": f"/missions/{mission.id}"},
    ]
    detail = client.get(f"{API}/{linked.id}", headers=_bearer(member)).json()
    assert detail["links"] == payload["links"]
    assert detail["source_report_id"] == str(report.id)
    assert detail["source_mission_id"] == str(mission.id)

    payload = client.get(f"{API}/{hidden_doc.id}/content", headers=_bearer(member)).json()
    assert payload["links"] == []
    assert "Hidden report" not in payload.get("content", "")


def test_report_link_falls_back_to_the_missions_result_report(client, db_session, rbac_on):
    member = _user(db_session)
    project = _project(db_session, owner=member)
    mission = _mission(db_session, project, owner=member)
    report = _report(db_session, project, owner=member, title="Mission result")
    mission.result_report_id = report.id
    db_session.commit()
    document = _document(db_session, project, source_mission_id=mission.id, content="z")
    payload = client.get(f"{API}/{document.id}/content", headers=_bearer(member)).json()
    assert [link["kind"] for link in payload["links"]] == ["report", "mission"]
    assert payload["links"][0]["title"] == "Mission result"

    unreadable = _mission(db_session, project, owner=None)
    unreadable.result_report_id = report.id
    db_session.commit()
    orphan = _document(db_session, project, source_mission_id=unreadable.id, content="q")
    payload = client.get(f"{API}/{orphan.id}/content", headers=_bearer(member)).json()
    assert payload["links"] == []


def test_document_read_no_longer_ships_content_or_raw_bytes(client, db_session, auth_headers):
    project = _project(db_session)
    document = _document(db_session, project, content="full text", raw_content=b"bytes")
    db_session.add(DocumentChunk(document_id=document.id, chunk_index=0, content="full text", token_count=2))
    db_session.commit()
    payload = client.get(f"{API}/{document.id}", headers=auth_headers).json()
    assert "content" not in payload
    assert "raw_content" not in payload
    assert payload["preview"] == "full text"
    assert payload["source_origin"] == "upload"
    assert payload["links"] == []
    schema = app.openapi()["components"]["schemas"]["DocumentRead"]["properties"]
    assert "content" not in schema and "raw_content" not in schema
    assert "content" in app.openapi()["components"]["schemas"]["DocumentCreate"]["properties"]
