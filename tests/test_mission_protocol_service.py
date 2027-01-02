"""Unit tests for Mission Protocol service operations."""

from __future__ import annotations

from textwrap import dedent
from typing import Any
from uuid import UUID

import pytest

from app.models.mission import Mission
from app.models.mission_protocol import MissionProtocolDraft
from app.schemas.mission import MissionUpdate
from app.services.evidence_linking import EvidenceLinkingService
from app.services.mission_protocol_service import (
    MissionNotFoundError,
    MissionProtocolService,
)


def _mission_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "mission_id": "B3.2-demo",
        "title": "Protocol Engine",
        "summary": "Implement CRUD + YAML flows",
        "status": "draft",
        "research_statement": {
            "topic": "Mission Protocol",
            "objective": "Ship Protocol Engine",
            "scope": "Backend services",
        },
        "key_questions": [
            {
                "question": "How do we track progress?",
                "status": "answered",
                "answer": "Derived metrics",
            }
        ],
        "synthesis": {
            "key_insights": [
                "Mission Protocol gating enforces rigor with automated validators and telemetry hooks."
            ],
            "recommendations": ["Document gating outcomes in quality_gates.md"],
            "next_steps": ["Wire UI indicators to the quality status endpoint"],
        },
        "evidence": [
            {
                "evidence_id": "EV-101",
                "source": "docs/mission_protocol_validation.md",
                "summary": "Validation rules",
                "chunk_id": "00000000-0000-0000-0000-000000000001",
            }
        ],
        "quality_checkpoints": [
            {"gate": "research_statement", "status": "pass"},
            {"gate": "evidence_links", "status": "pass"},
            {"gate": "synthesis_quality", "status": "pass"},
            {"gate": "traceability", "status": "pass"},
            {"gate": "contradictions_resolved", "status": "pass"},
        ],
    }
    payload.update(overrides)
    return payload


def _service() -> MissionProtocolService:
    return MissionProtocolService(
        evidence_service=EvidenceLinkingService(require_entities=False)
    )


def test_export_canonical_mission_without_legacy_protocol(db_session, project):
    """Missions authored through today's form must export all compiler fields."""
    import yaml

    mission = Mission(
        project_id=project.id,
        mission_id="RECOVER-export",
        title="Canonical export",
        objective="Preserve canonical fields",
        success_criteria=["All fields survive"],
        context={"operator_note": "retain"},
        focus="specific focus",
        required_entities=["TraceLab"],
    )
    db_session.add(mission)
    db_session.commit()
    payload = yaml.safe_load(_service().export_mission_yaml(db_session, mission.id))
    assert payload == mission.to_mission_protocol()


def test_update_canonical_mission_without_legacy_protocol(db_session, project):
    """Ordinary updates must not require a legacy draft in context."""
    mission = Mission(
        project_id=project.id,
        mission_id="RECOVER-update",
        title="Canonical update",
        objective="Preserve updates",
        success_criteria=["Updates persist"],
        context={"operator_note": "retain"},
    )
    db_session.add(mission)
    db_session.commit()
    updated = _service().update_mission(
        db_session,
        mission.id,
        MissionUpdate(
            title="Revised canonical title", focus="new focus", tags=["recovered"]
        ),
    )
    assert updated.title == "Revised canonical title"
    assert updated.focus == "new focus"
    assert updated.tags == ["recovered"]
    assert updated.context == {"operator_note": "retain"}


def test_create_mission_uses_progress_metrics(db_session, project):
    service = _service()
    draft = MissionProtocolDraft.model_validate(_mission_payload())
    mission = service.create_mission_from_draft(
        db_session,
        project_id=project.id,
        draft=draft,
        writer=None,
    )
    assert mission.status == "completed"
    exec_meta = mission.execution_metadata or {}
    assert exec_meta.get("completion_percentage") == 100
    assert exec_meta["quality_gates"]["research_statement"]["status"] == "pass"


def test_update_mission_promotes_status_when_ready(db_session, project):
    service = _service()
    initial_payload = _mission_payload(
        mission_id="B3.2-update",
        evidence=[],
        key_questions=[{"question": "Q1", "status": "open"}],
        quality_checkpoints=[],
    )
    draft = MissionProtocolDraft.model_validate(initial_payload)
    mission = service.create_mission_from_draft(
        db_session,
        project_id=project.id,
        draft=draft,
        writer=None,
    )
    assert mission.status in {"draft", "in_progress"}

    # Update context with full draft that passes all quality gates
    update_payload = MissionProtocolDraft.model_validate(
        _mission_payload(mission_id="B3.2-update")
    )
    mission.context = update_payload.model_dump(mode="json")
    db_session.commit()

    updated = service.update_mission(
        db_session,
        mission.id,
        MissionUpdate(status="completed"),
    )
    assert updated.status == "completed"
    exec_meta = updated.execution_metadata or {}
    assert exec_meta.get("completion_percentage") == 100


def test_import_and_export_yaml_round_trip(db_session, project):
    service = _service()
    yaml_text = dedent(
        """
        mission_id: B3.2-import
        title: Imported Mission
        research_statement:
          topic: Mission Protocol
          objective: Import YAML
          scope: Backend
        key_questions:
          - question: How to import?
            status: answered
            answer: Via helper
        synthesis:
          key_insights:
            - YAML works and feeds the automated quality gating pipeline.
          recommendations:
            - Publish the import results to telemetry.
          next_steps:
            - Build UI wiring for quality gates.
        evidence:
          - evidence_id: EV-1
            source: docs
            summary: YAML proof
            chunk_id: 00000000-0000-0000-0000-000000000001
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
        """
    ).strip()

    mission = service.import_mission_yaml(
        db_session,
        project_id=project.id,
        yaml_text=yaml_text,
        writer=None,
    )
    exported = service.export_mission_yaml(db_session, mission.id)
    assert "mission_id: B3.2-import" in exported


def test_get_mission_raises_for_missing_record(db_session):
    service = _service()
    with pytest.raises(MissionNotFoundError):
        service.get_mission(db_session, UUID("00000000-0000-0000-0000-000000000000"))
