"""Tests for the submit-time lint gate (T40.3).

Covers every lint rule with positive (fires) + negative (passes) cases, then
integration tests that hit POST /api/v1/missions/{id}/submit and assert the
422 / 200+warnings response shapes.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.mission import Mission
from app.models.project import Project
from app.services.mission_linter import (
    BroadObjectiveNeedsEntities,
    DistributivePhrasingNeedsEntities,
    ExclusionLanguageNeedsExcludedEntities,
    StructuralOutputNeedsShape,
    WithoutMayMeanExclusion,
    lint_mission_for_submit,
)


@dataclass
class _MissionStub:
    """Lightweight stand-in for the Mission ORM model when testing rules
    directly. Lets us skip DB setup for pure-regex assertions."""

    title: str = "Test"
    objective: str = "A test objective."
    success_criteria: list[str] | None = None
    deliverables: list[str] | None = None
    required_entities: list[str] | None = None
    excluded_entities: list[str] | None = None
    expected_output_schema: dict[str, Any] | None = None
    background: str | None = None
    focus: str | None = None
    constraints: list[str] | None = None


# ---------------------------------------------------------------------------
# DistributivePhrasingNeedsEntities
# ---------------------------------------------------------------------------


class TestDistributivePhrasingRule:
    rule = DistributivePhrasingNeedsEntities()

    @pytest.mark.parametrize(
        "criterion",
        [
            "Summarize each competitor's positioning",
            "For every market segment, identify the top 3 players",
            "Document findings per region",
            "For each vertical, compare pricing models",
        ],
    )
    def test_fires_when_distributive_and_no_entities(self, criterion: str):
        mission = _MissionStub(
            title="Analysis",
            objective="Do the thing.",
            success_criteria=[criterion],
        )
        violations = self.rule.check(mission)
        assert len(violations) == 1
        assert violations[0].rule == self.rule.name
        assert violations[0].field == "success_criteria"

    def test_passes_when_required_entities_supplied(self):
        mission = _MissionStub(
            success_criteria=["Summarize each competitor's positioning"],
            required_entities=["Acme Corp", "Globex"],
        )
        assert self.rule.check(mission) == []

    def test_passes_when_two_proper_nouns_present(self):
        mission = _MissionStub(
            title="Benchmarking Tesla and Rivian",
            objective="Compare battery cost per kWh across the two manufacturers.",
            success_criteria=["Summarize each vendor's range claims"],
        )
        assert self.rule.check(mission) == []

    def test_passes_when_no_distributive_phrasing(self):
        mission = _MissionStub(
            success_criteria=["Summarize the top three players"],
        )
        assert self.rule.check(mission) == []


# ---------------------------------------------------------------------------
# StructuralOutputNeedsShape
# ---------------------------------------------------------------------------


class TestStructuralOutputRule:
    rule = StructuralOutputNeedsShape()

    @pytest.mark.parametrize(
        "criterion",
        [
            "Produce an executive summary",
            "Build a comparison table of features",
            "Render the output as a matrix",
            "Deliver as markdown",
            "Include columns for price, latency, and rating",
            "Group findings into sections",
            "Use clear headings",
        ],
    )
    def test_fires_when_structural_output_but_no_shape(self, criterion: str):
        mission = _MissionStub(success_criteria=[criterion])
        violations = self.rule.check(mission)
        assert len(violations) == 1
        assert violations[0].rule == self.rule.name

    def test_passes_when_deliverables_present(self):
        mission = _MissionStub(
            success_criteria=["Produce an executive summary"],
            deliverables=["summary.md"],
        )
        assert self.rule.check(mission) == []

    def test_passes_when_expected_output_schema_present(self):
        mission = _MissionStub(
            success_criteria=["Build a comparison table"],
            expected_output_schema={"type": "object", "properties": {}},
        )
        assert self.rule.check(mission) == []

    def test_empty_expected_output_schema_does_not_satisfy(self):
        """An empty dict is not a real schema."""
        mission = _MissionStub(
            success_criteria=["Build a comparison table"],
            expected_output_schema={},
        )
        assert len(self.rule.check(mission)) == 1

    def test_passes_when_no_structural_terms(self):
        mission = _MissionStub(success_criteria=["Return key insights."])
        assert self.rule.check(mission) == []


# ---------------------------------------------------------------------------
# ExclusionLanguageNeedsExcludedEntities
# ---------------------------------------------------------------------------


class TestExclusionLanguageRule:
    rule = ExclusionLanguageNeedsExcludedEntities()

    @pytest.mark.parametrize(
        "prose_field,text",
        [
            ("objective", "Research enterprise SaaS pricing but exclude consumer apps."),
            ("objective", "Cover the market; ignore products released before 2020."),
            ("background", "We have prior coverage — don't include anything from 2022."),
            ("focus", "Peer-reviewed papers; exclude those with industry funding."),
            ("objective", "Do not include vendors on the gov-ban list."),
        ],
    )
    def test_fires_when_exclusion_language_but_empty_excluded_entities(
        self, prose_field: str, text: str
    ):
        mission = _MissionStub(**{prose_field: text})
        violations = self.rule.check(mission)
        assert len(violations) == 1
        assert violations[0].field == prose_field

    def test_passes_when_excluded_entities_populated(self):
        mission = _MissionStub(
            objective="Research SaaS; exclude consumer apps.",
            excluded_entities=["consumer apps", "B2C"],
        )
        assert self.rule.check(mission) == []

    def test_passes_when_no_exclusion_language(self):
        mission = _MissionStub(objective="Summarize the enterprise SaaS landscape.")
        assert self.rule.check(mission) == []

    @pytest.mark.parametrize(
        "prose_field,text",
        [
            # The sentence Meridian reported on 2026-11-14: "without" describes the source,
            # it does not ask for anything to be left out.
            ("focus", "Include archive records described without a date where the collection names them."),
            ("objective", "Estimate the effect without relying on survey data."),
            ("background", "The 2019 memo was circulated without a date or an author."),
            ("focus", "WITHOUT further funding the programme ends; report what happens next."),
        ],
    )
    def test_the_word_without_alone_is_not_exclusion_language(self, prose_field: str, text: str):
        mission = _MissionStub(**{prose_field: text})
        assert self.rule.check(mission) == []

    def test_an_explicit_exclusion_word_still_fires_beside_without(self):
        mission = _MissionStub(
            focus="Include records described without a date, but exclude press releases."
        )
        violations = self.rule.check(mission)
        assert len(violations) == 1
        assert violations[0].field == "focus"
        assert "'exclude'" in violations[0].message


# ---------------------------------------------------------------------------
# WithoutMayMeanExclusion (soft warning)
# ---------------------------------------------------------------------------

class TestWithoutMayMeanExclusionRule:
    """A bare "without" no longer refuses a submit, so the author is told it was seen."""

    rule = WithoutMayMeanExclusion()

    @pytest.mark.parametrize(
        "prose_field,text",
        [
            ("focus", "Compare the vendors without Acme Corp."),
            ("objective", "List the 2024 filings without the amended ones."),
            ("background", "Earlier coverage was written without the EU market."),
            ("focus", "Include archive records described without a date where the collection names them."),
            ("objective", "WITHOUT Globex, rank the remaining suppliers."),
        ],
    )
    def test_warns_when_a_field_says_without_and_nothing_is_excluded(self, prose_field: str, text: str):
        violations = self.rule.check(_MissionStub(**{prose_field: text}))
        assert [(v.rule, v.field) for v in violations] == [("without-may-mean-exclusion", prose_field)]
        assert "excluded_entities" in violations[0].message
        assert "excluded_entities" in (violations[0].suggestion or "")

    def test_it_is_a_warning_and_never_refuses(self):
        result = lint_mission_for_submit(_MissionStub(focus="Compare the vendors without Acme Corp."))
        assert result.errors == []
        assert [(w.rule, w.field) for w in result.warnings] == [("without-may-mean-exclusion", "focus")]

    def test_names_every_field_that_says_it(self):
        mission = _MissionStub(
            objective="Estimate the effect without relying on survey data.",
            background="Nothing to note.",
            focus="Compare the vendors without Acme Corp.",
        )
        assert [v.field for v in self.rule.check(mission)] == ["objective", "focus"]

    @pytest.mark.parametrize("excluded", [["Acme Corp"], ["Acme Corp", "Globex"]])
    def test_is_quiet_when_something_is_excluded(self, excluded):
        mission = _MissionStub(focus="Compare the vendors without Acme Corp.", excluded_entities=excluded)
        assert self.rule.check(mission) == []

    def test_an_empty_list_of_excluded_entities_excludes_nothing(self):
        mission = _MissionStub(focus="Compare the vendors without Acme Corp.", excluded_entities=[])
        assert [v.field for v in self.rule.check(mission)] == ["focus"]

    def test_is_quiet_when_the_submit_is_already_refused_for_exclusion_language(self):
        mission = _MissionStub(
            objective="Rank the suppliers without Globex.",
            focus="Include records described without a date, but exclude press releases.",
        )
        assert self.rule.check(mission) == []
        result = lint_mission_for_submit(mission)
        assert [e.rule for e in result.errors] == ["exclusion-language-needs-excluded-entities"]
        assert [w.rule for w in result.warnings if w.rule == "without-may-mean-exclusion"] == []

    @pytest.mark.parametrize(
        "text",
        [
            "Summarize the enterprise SaaS landscape.",
            "Cover the Withoutabox archive and what replaced it.",
            "Compare pricing with and with-out discounts.",
        ],
    )
    def test_is_quiet_when_the_word_is_not_there(self, text: str):
        for prose_field in ("objective", "background", "focus"):
            assert self.rule.check(_MissionStub(**{prose_field: text})) == []

    def test_reads_the_same_three_fields_as_the_rule_that_refuses(self):
        mission = _MissionStub(
            title="Vendors without Acme",
            success_criteria=["Return three findings without duplicates."],
            deliverables=["A table without empty rows."],
            constraints=["Finish without paid sources."],
        )
        assert self.rule.check(mission) == []


# ---------------------------------------------------------------------------
# BroadObjectiveNeedsEntities (soft warning)
# ---------------------------------------------------------------------------


class TestBroadObjectiveRule:
    rule = BroadObjectiveNeedsEntities()

    def test_warns_on_long_objective_with_no_entities(self):
        mission = _MissionStub(
            objective=(
                "write a research report exploring the history and current state "
                "of the relevant market and highlighting opportunities and risks"
            ),
        )
        violations = self.rule.check(mission)
        assert len(violations) == 1
        assert self.rule.severity == "warning"

    def test_skips_short_objective(self):
        mission = _MissionStub(objective="Brief scan.")
        assert self.rule.check(mission) == []

    def test_skips_when_required_entities_present(self):
        mission = _MissionStub(
            objective=(
                "write a long research report about the general market landscape "
                "without targeting any specific company or product for context"
            ),
            required_entities=["Anthropic"],
        )
        assert self.rule.check(mission) == []

    def test_skips_when_proper_nouns_present(self):
        mission = _MissionStub(
            objective=(
                "Analyze the competitive landscape around Anthropic and OpenAI "
                "focusing on developer adoption trends over the past 18 months."
            ),
        )
        assert self.rule.check(mission) == []


class TestProjectPrivateReferenceRule:
    """A paid web researcher cannot resolve implicit project-local inputs."""

    @pytest.mark.parametrize("field,text", [
        ("objective", "Synthesize M1–M6."),
        ("success_criteria", "Adjudicate seven flagged citations tagged do-not-cite-as-established in this project."),
        ("deliverables", "A synthesis of previous mission reports."),
        ("constraints", "Use this project's documents as the evidence corpus."),
        ("objective", "Compare earlier mission reports."),
        ("objective", "Synthesize M1-M6."),
        ("objective", "Synthesize M1 — M6."),
    ])
    def test_warns_when_inputs_only_name_private_project_content(self, field, text):
        value = text if field == "objective" else [text]
        result = lint_mission_for_submit(_MissionStub(**{field: value}))
        warnings = [w for w in result.warnings if w.rule == "project-private-reference"]
        assert len(warnings) == 1
        assert warnings[0].field == field
        assert "public web" in warnings[0].message
        assert "background" in warnings[0].suggestion
        assert all(e.rule != "project-private-reference" for e in result.errors)

    @pytest.mark.parametrize("fields", [
        {"background": "This project's working thesis uses earlier mission reports M1–M6."},
        {"objective": "Assess public reports about open-source projects."},
        {"objective": "Research flagged citations listed below.", "background": "One: https://example.org/paper"},
        {"objective": "This project's working thesis is that records decay."},
        {"objective": "Compare Apple's M1 and M2 processors."},
    ])
    def test_leaves_context_and_explicit_web_research_alone(self, fields):
        result = lint_mission_for_submit(_MissionStub(**fields))
        assert not any(w.rule == "project-private-reference" for w in result.warnings)


# ---------------------------------------------------------------------------
# lint_mission_for_submit — aggregate
# ---------------------------------------------------------------------------


class TestLintAggregate:
    def test_clean_mission_returns_no_findings(self):
        mission = _MissionStub(
            title="Compare CCS vs supervised probing",
            objective="Contrast Contrast-Consistent Search with probing.",
            success_criteria=["Summarize key findings."],
            required_entities=["CCS", "probing"],
        )
        result = lint_mission_for_submit(mission)
        assert result.errors == []
        assert result.warnings == []

    def test_multiple_errors_aggregate(self):
        mission = _MissionStub(
            objective="Research the market but exclude paywalled sources.",
            success_criteria=[
                "Produce an executive summary",
                "Summarize each competitor",
            ],
        )
        result = lint_mission_for_submit(mission)
        rules_fired = {v.rule for v in result.errors}
        assert "distributive-phrasing-needs-entities" in rules_fired
        assert "structural-output-needs-shape" in rules_fired
        assert "exclusion-language-needs-excluded-entities" in rules_fired


# ---------------------------------------------------------------------------
# Integration — POST /missions/{id}/submit
# ---------------------------------------------------------------------------


def _make_project(db_session) -> Project:
    p = Project(name="Linter Project", description="for lint tests")
    db_session.add(p)
    db_session.commit()
    db_session.refresh(p)
    return p


def _make_mission(db_session, **overrides) -> Mission:
    defaults = dict(
        mission_id=f"LINT-{uuid.uuid4().hex[:6]}",
        title="Reasonable title",
        objective="This mission has a sensible objective that names the targets.",
        success_criteria=["Pass the lint gate."],
        status="draft",
    )
    defaults.update(overrides)
    mission = Mission(**defaults)
    db_session.add(mission)
    db_session.commit()
    db_session.refresh(mission)
    return mission


class TestSubmitEndpointLintIntegration:
    def test_hard_fail_returns_422_with_errors(self, auth_headers, db_session):
        project = _make_project(db_session)
        # Mission that fires distributive + structural rules.
        mission = _make_mission(
            db_session,
            project_id=project.id,
            objective="Generic market research.",
            success_criteria=[
                "Summarize each competitor's positioning",
                "Produce an executive summary",
            ],
        )
        client = TestClient(app)
        resp = client.post(
            f"/api/v1/missions/{mission.id}/submit",
            headers=auth_headers,
        )
        assert resp.status_code == 422, resp.text
        detail = resp.json()["detail"]
        rules = {e["rule"] for e in detail["errors"]}
        assert "distributive-phrasing-needs-entities" in rules
        assert "structural-output-needs-shape" in rules
        # Each error has the required envelope shape.
        for err in detail["errors"]:
            assert set(err.keys()) == {"rule", "field", "message", "suggestion"}

    def test_soft_warning_surfaces_but_does_not_block(self, auth_headers, db_session):
        project = _make_project(db_session)
        # Broad long objective with no entities — only the soft rule fires.
        # Keep prose clear of exclusion-language / distributive / structural
        # triggers so we test the warning path in isolation.
        mission = _make_mission(
            db_session,
            project_id=project.id,
            objective=(
                "write a research report exploring broad market landscape "
                "themes and opportunities in the space, with a general "
                "overview tone rather than specific targeting"
            ),
            success_criteria=["Return key insights."],
        )
        client = TestClient(app)
        resp = client.post(
            f"/api/v1/missions/{mission.id}/submit",
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "queued"
        rules = {w["rule"] for w in body.get("warnings", [])}
        assert "broad-objective-no-entities" in rules

    def test_private_project_inputs_warn_without_blocking_submission(self, auth_headers, db_session):
        project = _make_project(db_session)
        mission = _make_mission(
            db_session, project_id=project.id,
            objective="Synthesize M1–M6.", success_criteria=["Return key findings."],
        )
        response = TestClient(app).post(
            f"/api/v1/missions/{mission.id}/submit", headers=auth_headers,
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "queued"
        assert "project-private-reference" in {w["rule"] for w in response.json()["warnings"]}

    def test_clean_mission_submits_with_empty_warnings(self, auth_headers, db_session):
        project = _make_project(db_session)
        mission = _make_mission(
            db_session,
            project_id=project.id,
            objective="Compare Acme Corp against Globex on developer experience.",
            success_criteria=["Return three ranked findings."],
            required_entities=["Acme Corp", "Globex"],
        )
        client = TestClient(app)
        resp = client.post(
            f"/api/v1/missions/{mission.id}/submit",
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "queued"
        assert body["warnings"] == []

    def test_a_focus_that_says_without_submits(self, auth_headers, db_session):
        project = _make_project(db_session)
        mission = _make_mission(
            db_session,
            project_id=project.id,
            objective="Compare Acme Corp against Globex on developer experience.",
            success_criteria=["Return three ranked findings."],
            required_entities=["Acme Corp", "Globex"],
            focus="Include archive records described without a date where the collection names them.",
        )
        resp = TestClient(app).post(
            f"/api/v1/missions/{mission.id}/submit",
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "queued"
        # It submits, and says that it saw the word.
        assert [(w["rule"], w["field"]) for w in resp.json()["warnings"]] == [("without-may-mean-exclusion", "focus")]

    def test_a_focus_that_says_without_submits_quietly_when_something_is_excluded(self, auth_headers, db_session):
        project = _make_project(db_session)
        mission = _make_mission(
            db_session,
            project_id=project.id,
            objective="Compare Acme Corp against Globex on developer experience.",
            success_criteria=["Return three ranked findings."],
            required_entities=["Acme Corp", "Globex"],
            excluded_entities=["Initech"],
            focus="Compare the two without Initech.",
        )
        resp = TestClient(app).post(
            f"/api/v1/missions/{mission.id}/submit",
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["warnings"] == []

    def test_a_focus_with_an_explicit_exclusion_is_still_refused(self, auth_headers, db_session):
        project = _make_project(db_session)
        mission = _make_mission(
            db_session,
            project_id=project.id,
            objective="Compare Acme Corp against Globex on developer experience.",
            success_criteria=["Return three ranked findings."],
            required_entities=["Acme Corp", "Globex"],
            focus="Include records described without a date, but exclude press releases.",
        )
        resp = TestClient(app).post(
            f"/api/v1/missions/{mission.id}/submit",
            headers=auth_headers,
        )
        assert resp.status_code == 422, resp.text
        rules = {e["rule"] for e in resp.json()["detail"]["errors"]}
        assert rules == {"exclusion-language-needs-excluded-entities"}

    def test_hard_fail_preserves_draft_status(self, auth_headers, db_session):
        """The mission must NOT transition to queued on a 422 lint fail."""
        project = _make_project(db_session)
        mission = _make_mission(
            db_session,
            project_id=project.id,
            success_criteria=[
                "Summarize each competitor's positioning",
                "Produce an executive summary",
            ],
        )
        mission_uuid = mission.id
        client = TestClient(app)
        resp = client.post(
            f"/api/v1/missions/{mission_uuid}/submit",
            headers=auth_headers,
        )
        assert resp.status_code == 422

        # Fetch the mission back — status must still be draft.
        get_resp = client.get(
            f"/api/v1/missions/{mission_uuid}",
            headers=auth_headers,
        )
        assert get_resp.status_code == 200
        assert get_resp.json()["status"] == "draft"
