"""A mission report reads, exports and is promoted with the mission's full result text.

The copy the server writes for a mission holds a short shell rendered from the protocol.
The mission's own result text is what a reader wants, so reads, exports and promotion fall
back to it for that copy, and only for that copy: a report that a caller linked to a mission
by hand keeps its own text. The copy is known by the marker the server writes in its prompt
together with the mission's link to it; the report's origin alone does not tell.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import generate_api_key, get_key_prefix, hash_api_key
from app.main import app
from app.models.api_key import APIKey
from app.models.document import Document
from app.models.project import Project
from app.models.report import Report
from app.models.space_member import SpaceMember
from app.models.workspace import Workspace
from app.services.auto_report import (
    auto_report_prompt,
    is_server_written_copy,
    legacy_auto_report_prompt,
    mission_report_text,
)
from tests.test_home_api import actor, mission

SHELL = "# Research: Research the evidence\n\n## Key insights\n\n- One line from the protocol.\n"
RESULT = (
    "# What the archive holds\n\n"
    + "\n\n".join(
        f"Paragraph {n}: the record is described without a date. [{n}](https://example.test/source-{n})"
        for n in range(1, 41)
    )
    + "\n"
)
OWN_TEXT = "# A summary a person wrote\n\nShorter than the result, and theirs.\n"


@pytest.fixture(autouse=True)
def _a_promotion_service_of_its_own(monkeypatch):
    """The promote route keeps one service for the process, and that service keeps its ingestion service.

    A stand-in made under a patch in one test must not be the ingestion service of the next.
    """
    import app.services.report_promotion as report_promotion

    monkeypatch.setattr(report_promotion, "_service", None)


def _project(db, **fields) -> Project:
    project = Project(name="Mission report text", description="for the full-text fallback", **fields)
    db.add(project)
    db.flush()
    return project


def _server_copy(db, run, *, legacy: bool = False, **fields) -> Report:
    """The report as the server writes it for a mission, linked to that mission."""
    prompt = (legacy_auto_report_prompt if legacy else auto_report_prompt)(run.mission_id)
    report = Report(
        title=f"Research: {run.title}", content=SHELL, origin="mission", report_type="markdown",
        status="draft", prompt=prompt, project_id=run.project_id, **fields,
    )
    db.add(report)
    db.flush()
    run.result_report_id = report.id
    db.commit()
    return report


def _linked_by_hand(db, run, *, prompt: str | None = None, **fields) -> Report:
    """A report somebody wrote and then linked to the mission: same origin, its own text."""
    report = Report(
        title="My summary", content=OWN_TEXT, origin="mission", report_type="markdown",
        status="draft", prompt=prompt, project_id=run.project_id, **fields,
    )
    db.add(report)
    db.flush()
    run.result_report_id = report.id
    db.commit()
    return report


# ---------------------------------------------------------------------------
# Which report is the server's own copy
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("legacy", [False, True])
def test_the_server_copy_is_known_by_its_marker_and_the_mission_link(db_session, legacy):
    run = mission(db_session, "completed", result_markdown=RESULT)
    report = _server_copy(db_session, run, legacy=legacy)
    assert is_server_written_copy(report, run)
    assert mission_report_text(report, run) == RESULT


@pytest.mark.parametrize("prompt", [None, "", "Summarise the findings for the board"])
def test_a_report_linked_by_hand_is_not_the_server_copy(db_session, prompt):
    run = mission(db_session, "completed", result_markdown=RESULT)
    report = _linked_by_hand(db_session, run, prompt=prompt)
    assert not is_server_written_copy(report, run)
    assert mission_report_text(report, run) == OWN_TEXT


def test_another_missions_marker_does_not_count(db_session):
    run = mission(db_session, "completed", result_markdown=RESULT)
    other = mission(db_session, "completed", result_markdown="Another mission's result.\n")
    report = _linked_by_hand(db_session, run, prompt=auto_report_prompt(other.mission_id))
    assert not is_server_written_copy(report, run)
    assert not is_server_written_copy(report, other)
    assert mission_report_text(report, run) == OWN_TEXT


def test_the_marker_without_the_link_does_not_count(db_session):
    run = mission(db_session, "completed", result_markdown=RESULT)
    report = _server_copy(db_session, run)
    run.result_report_id = None
    db_session.commit()
    assert not is_server_written_copy(report, run)
    assert mission_report_text(report, run) == SHELL
    assert mission_report_text(report, None) == SHELL


@pytest.mark.parametrize("empty", [None, "", "  \n\t\n"])
def test_the_server_copy_keeps_its_stored_text_when_the_mission_has_no_result(db_session, empty):
    run = mission(db_session, "completed", result_markdown=empty)
    report = _server_copy(db_session, run)
    assert mission_report_text(report, run) == SHELL


# ---------------------------------------------------------------------------
# Reading and exporting
# ---------------------------------------------------------------------------


def test_reading_a_mission_report_returns_the_result_text(db_session, auth_headers):
    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=RESULT, project_id=project.id)
    report = _server_copy(db_session, run)
    assert len(SHELL) < 0.1 * len(RESULT), "the fixture's shell must be far shorter than the result"

    with TestClient(app) as client:
        detail = client.get(f"/api/v1/reports/{report.id}", headers=auth_headers)
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["content"] == RESULT
    # Everything else about the report is still the report's own.
    assert body["title"] == report.title and body["prompt"] == report.prompt and body["origin"] == "mission"

    # Reading changes nothing that is stored.
    db_session.expire_all()
    assert db_session.get(Report, report.id).content == SHELL


@pytest.mark.parametrize("format", ["md", "txt", "json"])
def test_exporting_a_mission_report_carries_the_result_text(db_session, auth_headers, format):
    run = mission(db_session, "completed", result_markdown=RESULT)
    report = _server_copy(db_session, run)
    title = report.title
    with TestClient(app) as client:
        response = client.get(f"/api/v1/reports/{report.id}/export", params={"format": format}, headers=auth_headers)
    assert response.status_code == 200, response.text
    text = response.content.decode("utf-8")
    if format == "md":
        assert text == f"# {title}\n\n{RESULT}"
    elif format == "txt":
        assert text == f"{title}\n{'=' * len(title)}\n\n{RESULT}"
    else:
        assert json.loads(text)["content"] == RESULT


def test_renaming_a_mission_report_answers_with_the_result_text(db_session, auth_headers):
    run = mission(db_session, "completed", result_markdown=RESULT)
    report = _server_copy(db_session, run)
    with TestClient(app) as client:
        response = client.put(f"/api/v1/reports/{report.id}", json={"title": "Renamed"}, headers=auth_headers)
    assert response.status_code == 200, response.text
    assert response.json()["title"] == "Renamed"
    assert response.json()["content"] == RESULT


def test_a_report_linked_by_hand_reads_and_exports_its_own_text(db_session, auth_headers):
    run = mission(db_session, "completed", result_markdown=RESULT)
    report = _linked_by_hand(db_session, run)
    with TestClient(app) as client:
        assert client.get(f"/api/v1/reports/{report.id}", headers=auth_headers).json()["content"] == OWN_TEXT
        exported = client.get(f"/api/v1/reports/{report.id}/export?format=md", headers=auth_headers)
    assert exported.content.decode("utf-8") == f"# My summary\n\n{OWN_TEXT}"


def test_a_written_report_is_untouched(db_session, auth_headers):
    report = Report(title="Written", content="Authored text.\n", origin="written")
    db_session.add(report)
    db_session.commit()
    with TestClient(app) as client:
        assert client.get(f"/api/v1/reports/{report.id}", headers=auth_headers).json()["content"] == "Authored text.\n"


def _space(db) -> Workspace:
    space = Workspace(name=f"Space {uuid4().hex[:6]}")
    db.add(space)
    db.flush()
    return space


def _join(db, user, space) -> None:
    db.add(SpaceMember(workspace_id=space.id, user_id=user.id))
    db.flush()


def _key_headers(db, user) -> dict[str, str]:
    raw = generate_api_key()
    db.add(APIKey(user_id=user.id, name="reader", key_hash=hash_api_key(raw), key_prefix=get_key_prefix(raw)))
    db.commit()
    return {"X-API-Key": raw}


ROUTES = ["get", "export md", "export txt", "export json", "put"]


def _every_read(client, report_id, headers) -> dict[str, tuple[int, str]]:
    """Each route that returns a report's text, as (status, everything it sent back)."""
    answers = {"get": client.get(f"/api/v1/reports/{report_id}", headers=headers)}
    for format in ("md", "txt", "json"):
        answers[f"export {format}"] = client.get(
            f"/api/v1/reports/{report_id}/export", params={"format": format}, headers=headers
        )
    answers["put"] = client.put(f"/api/v1/reports/{report_id}", json={"status": "draft"}, headers=headers)
    return {route: (answer.status_code, answer.text) for route, answer in answers.items()}


def test_only_a_reader_of_the_mission_gets_the_result_text_on_any_route(db_session, monkeypatch):
    """The result text is the mission's. A report's own read grant does not extend to it."""
    monkeypatch.setattr(settings, "rbac_enabled", True)
    inside, outside = _space(db_session), _space(db_session)
    member, member_token = actor(db_session)
    viewer, viewer_token = actor(db_session, role="viewer")
    outsider, outsider_token = actor(db_session)
    report_owner, owner_token = actor(db_session)  # owns the report row and is in no space
    _join(db_session, member, inside)
    _join(db_session, viewer, inside)
    _join(db_session, outsider, outside)
    project = _project(db_session, workspace_id=inside.id)
    run = mission(db_session, "completed", result_markdown=RESULT, project_id=project.id)
    report = _server_copy(db_session, run, owner_id=report_owner.id)
    callers = {
        "member, signed in": member_token,
        "member, with a key": _key_headers(db_session, member),
        "viewer": viewer_token,
        "outsider, signed in": outsider_token,
        "outsider, with a key": _key_headers(db_session, outsider),
        "report owner, signed in": owner_token,
        "report owner, with a key": _key_headers(db_session, report_owner),
    }
    in_the_result_only = "Paragraph 7: the record is described without a date."
    assert in_the_result_only in RESULT and in_the_result_only not in SHELL

    with TestClient(app) as client:
        reads = {name: _every_read(client, report.id, headers) for name, headers in callers.items()}
        mission_status = {name: client.get(f"/api/v1/missions/{run.id}", headers=headers).status_code
                          for name, headers in callers.items()}

    def routes_with_the_result(name):
        return [route for route in ROUTES if in_the_result_only in reads[name][route][1]]

    def statuses(name):
        return {reads[name][route][0] for route in ROUTES}

    for name in ("member, signed in", "member, with a key", "viewer"):
        assert mission_status[name] == 200, name
        assert routes_with_the_result(name) == ROUTES, name
    for name in ("outsider, signed in", "outsider, with a key"):
        assert mission_status[name] == 403, name
        assert statuses(name) == {403}, name
        assert routes_with_the_result(name) == [], name
    for name in ("report owner, signed in", "report owner, with a key"):
        # May read the report, may not read the mission: the stored text, on every route.
        assert mission_status[name] == 403, name
        assert statuses(name) == {200}, name
        assert routes_with_the_result(name) == [], name
        assert json.loads(reads[name]["get"][1])["content"] == SHELL, name
        assert reads[name]["export md"][1] == f"# {report.title}\n\n{SHELL}", name
        assert reads[name]["export txt"][1].endswith(f"\n\n{SHELL}"), name
        assert json.loads(reads[name]["export json"][1])["content"] == SHELL, name

    # The same reader gets the result once the mission is theirs to read.
    run.owner_id = report_owner.id
    db_session.commit()
    with TestClient(app) as client:
        assert client.get(f"/api/v1/reports/{report.id}", headers=owner_token).json()["content"] == RESULT


# ---------------------------------------------------------------------------
# More than one mission linked to the same report
# ---------------------------------------------------------------------------

LOW = UUID("00000000-0000-4000-8000-000000000001")
HIGH = UUID("ffffffff-ffff-4fff-8fff-ffffffffffff")


@pytest.mark.parametrize("copy_has_the_lower_id", [True, False])
def test_a_second_mission_linked_to_the_report_changes_neither_its_text_nor_its_label(
    db_session, auth_headers, copy_has_the_lower_id
):
    """Only the mission whose copy this is supplies the text and the label, whichever is found first."""
    project = _project(db_session)
    run = mission(db_session, "completed", id=LOW if copy_has_the_lower_id else HIGH,
                  result_markdown=RESULT, project_id=project.id)
    run.title = "The mission that ran"
    other = mission(db_session, "completed", id=HIGH if copy_has_the_lower_id else LOW,
                    result_markdown="Another mission's result.\n", project_id=project.id)
    other.title = "A mission linked by hand"
    report = _server_copy(db_session, run)
    other.result_report_id = report.id
    db_session.commit()
    title, run_id = report.title, run.id

    with TestClient(app) as client:
        body = client.get(f"/api/v1/reports/{report.id}", headers=auth_headers).json()
        exported = {
            format: client.get(f"/api/v1/reports/{report.id}/export", params={"format": format},
                               headers=auth_headers).text
            for format in ("md", "txt", "json")
        }
    assert body["content"] == RESULT
    assert body["origin_label"] == "Results of mission The mission that ran"
    assert body["origin_href"] == f"/missions/{run_id}?tab=results"
    assert exported["md"] == f"# {title}\n\n{RESULT}"
    assert exported["txt"].endswith(f"\n\n{RESULT}")
    assert json.loads(exported["json"])["content"] == RESULT


@pytest.mark.parametrize("first_linked_has_the_lower_id", [True, False])
def test_a_report_that_two_missions_only_point_at_keeps_its_text_and_one_steady_label(
    db_session, auth_headers, first_linked_has_the_lower_id
):
    """Neither mission wrote it, so the text is the report's own; the label names the later mission by id."""
    project = _project(db_session)
    first = mission(db_session, "completed", id=LOW if first_linked_has_the_lower_id else HIGH,
                    result_markdown=RESULT, project_id=project.id)
    second = mission(db_session, "completed", id=HIGH if first_linked_has_the_lower_id else LOW,
                     result_markdown="Another mission's result.\n", project_id=project.id)
    first.title, second.title = "Linked first", "Linked second"
    report = _linked_by_hand(db_session, first)
    second.result_report_id = report.id
    db_session.commit()
    later = first if first.id == HIGH else second
    expected = (f"Results of mission {later.title}", f"/missions/{later.id}?tab=results")

    with TestClient(app) as client:
        for _ in range(3):
            body = client.get(f"/api/v1/reports/{report.id}", headers=auth_headers).json()
            assert body["content"] == OWN_TEXT
            assert (body["origin_label"], body["origin_href"]) == expected


@patch("app.services.report_promotion.DocumentIngestionService")
@pytest.mark.parametrize("copy_has_the_lower_id", [True, False])
def test_a_report_two_missions_link_to_is_promoted_with_its_own_missions_text(
    mock_class, db_session, copy_has_the_lower_id
):
    """Promotion is asked for one mission, and that mission decides: its copy, or a report it only points at."""
    from app.services.report_promotion import ReportPromotionService

    _ingestion(mock_class)
    project = _project(db_session)
    run = mission(db_session, "completed", id=LOW if copy_has_the_lower_id else HIGH,
                  result_markdown=RESULT, project_id=project.id)
    other = mission(db_session, "completed", id=HIGH if copy_has_the_lower_id else LOW,
                    result_markdown="Another mission's result.\n", project_id=project.id)
    report = _server_copy(db_session, run)
    other.result_report_id = report.id
    db_session.commit()

    assert mission_report_text(report, run) == RESULT
    assert mission_report_text(report, other) == SHELL
    assert ReportPromotionService().promote_report(db_session, other, report, writer=None).content == SHELL


# ---------------------------------------------------------------------------
# Promoting into a searchable document
# ---------------------------------------------------------------------------


def _ingestion(mock_class) -> MagicMock:
    ingestion = MagicMock()
    ingestion.process_document.return_value = {"status": "completed"}
    mock_class.return_value = ingestion
    return ingestion


@patch("app.services.report_promotion.DocumentIngestionService")
def test_promoting_a_mission_report_indexes_the_result_text(mock_class, db_session):
    from app.services.report_promotion import ReportPromotionService

    ingestion = _ingestion(mock_class)
    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=RESULT, project_id=project.id)
    report = _server_copy(db_session, run)

    document = ReportPromotionService().promote_report(db_session, run, report, writer=None)

    assert document.content == RESULT
    assert document.file_size == len(RESULT.encode("utf-8"))
    assert ingestion.process_document.call_args.kwargs["file_content"] == RESULT.encode("utf-8")
    # It is still recorded as promoted from this report and this mission.
    assert document.source_report_id == report.id and document.source_mission_id == run.id


@patch("app.services.report_promotion.DocumentIngestionService")
def test_promoting_a_report_linked_by_hand_indexes_its_own_text(mock_class, db_session):
    from app.services.report_promotion import ReportPromotionService

    ingestion = _ingestion(mock_class)
    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=RESULT, project_id=project.id)
    report = _linked_by_hand(db_session, run)

    document = ReportPromotionService().promote_report(db_session, run, report, writer=None)

    assert document.content == OWN_TEXT
    assert ingestion.process_document.call_args.kwargs["file_content"] == OWN_TEXT.encode("utf-8")


@patch("app.services.report_promotion.DocumentIngestionService")
def test_the_promote_route_indexes_the_result_text_of_a_mission_with_no_result_document(
    mock_class, db_session, auth_headers
):
    """The only state the route promotes from: see the refusals below."""
    _ingestion(mock_class)
    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=RESULT, project_id=project.id)
    _server_copy(db_session, run)

    with TestClient(app) as client:
        response = client.post(f"/api/v1/missions/{run.id}/promote-report", headers=auth_headers)
    assert response.status_code == 200, response.text

    db_session.expire_all()
    document = db_session.get(Document, response.json()["document_id"])
    assert document.content == RESULT


@patch("app.services.report_promotion.DocumentIngestionService")
@pytest.mark.parametrize("stamped", [True, False], ids=["names its mission", "from before documents named their mission"])
@pytest.mark.parametrize("deleted", [False, True], ids=["live", "deleted"])
def test_a_mission_that_has_a_result_document_is_not_promoted_again(
    mock_class, db_session, auth_headers, stamped, deleted
):
    """Promoting would store and index the whole result a second time beside the document that holds it.

    Result documents written before August 2026 do not name their mission; the mission still
    lists them, and that list is what the mission page goes by when it hides the button.
    """
    ingestion = _ingestion(mock_class)
    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=RESULT, project_id=project.id)
    _server_copy(db_session, run)
    own = Document(project_id=project.id, name=f"{run.mission_id}_report.md", content=RESULT.strip(),
                   source_mission_id=run.id if stamped else None,
                   deleted_at=datetime.utcnow() if deleted else None)
    db_session.add(own)
    db_session.flush()
    run.result_document_ids = [str(own.id)]
    db_session.commit()

    with TestClient(app) as client:
        response = client.post(f"/api/v1/missions/{run.id}/promote-report", headers=auth_headers)
    assert response.status_code == 409, response.text
    assert "already" in response.json()["detail"]
    ingestion.process_document.assert_not_called()
    db_session.expire_all()
    assert [document.id for document in db_session.query(Document).filter(Document.project_id == project.id)] == [own.id]


def test_a_promoted_mission_report_is_stored_and_split_from_the_result_by_the_real_pipeline(db_session, auth_headers):
    """No stand-in for ingestion here: the document and its passages come from the result, not the shell."""
    long_result = (
        "# What the archive holds\n\n"
        + "\n\n".join(
            f"Paragraph {n} of the result. " + f"A sentence about finding {n} with enough words to fill a passage. " * 12
            for n in range(1, 40)
        )
        + "\n"
    )
    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=long_result, project_id=project.id)
    _server_copy(db_session, run)

    with TestClient(app) as client:
        response = client.post(f"/api/v1/missions/{run.id}/promote-report", headers=auth_headers)
    assert response.status_code == 200, response.text

    db_session.expire_all()
    document = db_session.get(Document, UUID(response.json()["document_id"]))
    # Ingestion trims the text it stores, as it does for an uploaded file.
    assert document.content == long_result.strip()
    passages = sorted(document.chunks, key=lambda chunk: chunk.chunk_index)
    assert len(passages) > 1 and response.json()["chunk_count"] == len(passages)

    def squash(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    whole, cursor = squash(long_result), 0
    for passage in passages:
        found = whole.find(squash(passage.content)[:200], max(0, cursor - 2000))
        assert found >= 0, f"passage {passage.chunk_index} is not text from the result"
        cursor = found
    assert "Paragraph 1 of the result." in passages[0].content
    assert not any("One line from the protocol" in passage.content for passage in passages)
    # Asking again is refused: the mission now lists the promoted document.
    with TestClient(app) as client:
        assert client.post(f"/api/v1/missions/{run.id}/promote-report", headers=auth_headers).status_code == 409


@patch("app.services.report_promotion.DocumentIngestionService")
def test_an_empty_server_copy_is_promoted_from_the_result_text(mock_class, db_session):
    """The stored shell being empty must not block a promotion that has a result to index."""
    from app.services.report_promotion import ReportPromotionService

    _ingestion(mock_class)
    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=RESULT, project_id=project.id)
    report = _server_copy(db_session, run)
    report.content = ""
    db_session.commit()

    assert ReportPromotionService().promote_report(db_session, run, report, writer=None).content == RESULT


def test_a_report_with_no_text_at_all_is_still_refused(db_session):
    from app.services.report_promotion import ReportPromotionError, ReportPromotionService

    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=None, project_id=project.id)
    report = _server_copy(db_session, run)
    report.content = ""
    db_session.commit()

    with pytest.raises(ReportPromotionError, match="no content"):
        ReportPromotionService().promote_report(db_session, run, report, writer=None)
    assert db_session.query(Document).filter(Document.source_report_id == report.id).count() == 0
