"""A mission report reads, exports and is promoted with the mission's full result text.

The copy the server writes for a mission holds a short shell rendered from the protocol.
The mission's own result text is what a reader wants, so reads, exports and promotion fall
back to it for that copy, and only for that copy: a report that a caller linked to a mission
by hand keeps its own text. The copy is known by the marker the server writes in its prompt
together with the mission's link to it; the report's origin alone does not tell.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.models.document import Document
from app.models.project import Project
from app.models.report import Report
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


def _project(db) -> Project:
    project = Project(name="Mission report text", description="for the full-text fallback")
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
    document = Document(project_id=project.id, name=f"{run.mission_id}_report.md", content=RESULT,
                        source_mission_id=run.id)
    db_session.add(document)
    db_session.commit()
    assert len(SHELL) < 0.1 * len(document.content), "the fixture's shell must be far shorter than the result"

    with TestClient(app) as client:
        detail = client.get(f"/api/v1/reports/{report.id}", headers=auth_headers)
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["content"] == RESULT
    assert len(body["content"]) >= 0.9 * len(document.content)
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


def test_a_reader_who_cannot_read_the_mission_gets_the_stored_text(db_session, monkeypatch):
    """The result text is the mission's. A report's own read grant does not extend to it."""
    monkeypatch.setattr(settings, "rbac_enabled", True)
    reader, headers = actor(db_session)
    other, _ = actor(db_session)
    run = mission(db_session, "completed", result_markdown=RESULT, owner_id=other.id)
    report = _server_copy(db_session, run, owner_id=reader.id)
    with TestClient(app) as client:
        assert client.get(f"/api/v1/reports/{report.id}", headers=headers).json()["content"] == SHELL
        exported = client.get(f"/api/v1/reports/{report.id}/export?format=md", headers=headers)
        assert exported.content.decode("utf-8") == f"# {report.title}\n\n{SHELL}"
        assert RESULT[:60] not in exported.text

        run.owner_id = reader.id
        db_session.commit()
        assert client.get(f"/api/v1/reports/{report.id}", headers=headers).json()["content"] == RESULT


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

    document = ReportPromotionService().promote_report(db_session, run, report)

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

    document = ReportPromotionService().promote_report(db_session, run, report)

    assert document.content == OWN_TEXT
    assert ingestion.process_document.call_args.kwargs["file_content"] == OWN_TEXT.encode("utf-8")


@patch("app.services.report_promotion.DocumentIngestionService")
def test_the_promote_route_indexes_the_result_text(mock_class, db_session, auth_headers):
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
def test_an_empty_server_copy_is_promoted_from_the_result_text(mock_class, db_session):
    """The stored shell being empty must not block a promotion that has a result to index."""
    from app.services.report_promotion import ReportPromotionService

    _ingestion(mock_class)
    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=RESULT, project_id=project.id)
    report = _server_copy(db_session, run)
    report.content = ""
    db_session.commit()

    assert ReportPromotionService().promote_report(db_session, run, report).content == RESULT


def test_a_report_with_no_text_at_all_is_still_refused(db_session):
    from app.services.report_promotion import ReportPromotionError, ReportPromotionService

    project = _project(db_session)
    run = mission(db_session, "completed", result_markdown=None, project_id=project.id)
    report = _server_copy(db_session, run)
    report.content = ""
    db_session.commit()

    with pytest.raises(ReportPromotionError, match="no content"):
        ReportPromotionService().promote_report(db_session, run, report)
    assert db_session.query(Document).filter(Document.source_report_id == report.id).count() == 0
