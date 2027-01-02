"""OPS-2: in-app reconciler scheduler — tick outcomes and /health exposure."""

import asyncio
import logging
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.services import reconciler_scheduler as sched


@pytest.fixture(autouse=True)
def _reset_state():
    sched._state = sched.ReconcilerState()
    yield
    sched._state = sched.ReconcilerState()
    sched.stop_reconciler()


def _summary(scanned=5, eligible=2, repaired=2, failed=0, skipped_soft_deleted=0):
    return SimpleNamespace(
        scanned=scanned,
        eligible=eligible,
        repaired=repaired,
        failed=failed,
        skipped_soft_deleted=skipped_soft_deleted,
    )


def test_tick_success_records_ok(monkeypatch):
    monkeypatch.setattr(
        sched, "run_reconciliation_once",
        lambda: {
            "scanned": 5,
            "eligible": 2,
            "repaired": 2,
            "failed": 0,
            "skipped_soft_deleted": 3,
        },
    )
    asyncio.run(sched.run_tick())
    assert sched._state.last_status == "ok"
    assert sched._state.last_counts == {
        "scanned": 5,
        "eligible": 2,
        "repaired": 2,
        "failed": 0,
        "skipped_soft_deleted": 3,
    }
    assert sched._state.runs == 1
    assert sched._state.consecutive_errors == 0
    assert sched._state.last_run_at is not None


def test_success_evidence_uses_uvicorn_info_without_root_mutation(
    monkeypatch,
    caplog,
):
    """Success evidence must reach Uvicorn INFO without widening root logs."""
    from uvicorn.config import LOGGING_CONFIG

    root_level = logging.getLogger().level
    monkeypatch.setattr(
        sched,
        "run_reconciliation_once",
        lambda: {
            "scanned": 10,
            "eligible": 0,
            "repaired": 0,
            "failed": 0,
            "skipped_soft_deleted": 10,
        },
    )
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        asyncio.run(sched.run_tick())

    records = [
        record
        for record in caplog.records
        if record.getMessage().startswith("reconciler_run")
    ]
    assert len(records) == 1
    assert records[0].name == "uvicorn.error.reconciler"
    assert records[0].levelno == logging.INFO
    assert "status=ok scanned=10 eligible=0 repaired=0 failed=0" in (
        records[0].getMessage()
    )
    assert "skipped_soft_deleted=10" in records[0].getMessage()
    assert LOGGING_CONFIG["loggers"]["uvicorn.error"]["level"] == "INFO"
    assert logging.getLogger().level == root_level


def test_tick_partial_when_failures_present(monkeypatch):
    monkeypatch.setattr(
        sched, "run_reconciliation_once",
        lambda: {
            "scanned": 5,
            "eligible": 3,
            "repaired": 1,
            "failed": 2,
            "skipped_soft_deleted": 0,
        },
    )
    asyncio.run(sched.run_tick())
    assert sched._state.last_status == "partial"
    assert sched._state.last_counts["failed"] == 2


def test_tick_error_never_raises_and_records_error(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(sched, "run_reconciliation_once", boom)
    asyncio.run(sched.run_tick())
    assert sched._state.last_status == "error"
    assert sched._state.last_counts is None
    assert sched._state.consecutive_errors == 1
    # a subsequent success resets the error streak
    monkeypatch.setattr(
        sched, "run_reconciliation_once",
        lambda: {
            "scanned": 0,
            "eligible": 0,
            "repaired": 0,
            "failed": 0,
            "skipped_soft_deleted": 0,
        },
    )
    asyncio.run(sched.run_tick())
    assert sched._state.consecutive_errors == 0
    assert sched._state.runs == 2


def test_run_reconciliation_once_maps_summary(monkeypatch):
    class FakeService:
        def reconcile_completed(self, db, limit):
            assert limit == settings.reconciler_batch_limit
            return _summary(7, 3, 3, 0, 4)

    import app.services.result_materialization as rm
    import app.services.usage_recorder as usage

    monkeypatch.setattr(rm, "MissionResultMaterializationService", FakeService)
    # METER-0: the tick also sweeps terminal missions without a usage row.
    monkeypatch.setattr(usage, "sweep_unrecorded_terminal_missions", lambda db, limit: 2)
    # S69-READS: the pass also removes counted calls older than 180 days.
    monkeypatch.setattr(sched, "_prune_access_events", lambda db: 5)
    counts = sched.run_reconciliation_once()
    assert counts == {
        "scanned": 7,
        "eligible": 3,
        "repaired": 3,
        "failed": 0,
        "skipped_soft_deleted": 4,
        "usage_recorded": 2,
        "access_events_pruned": 5,
    }


def test_start_reconciler_gated_off_under_tests():
    # settings.environment == "test" in this suite → scheduler must refuse
    assert sched.start_reconciler() is False


def test_reconciler_health_shape():
    health = sched.reconciler_health()
    assert set(health) == {
        "enabled", "interval_seconds", "last_run_at", "last_status",
        "last_counts", "runs",
    }
    assert health["interval_seconds"] == settings.reconciler_interval_seconds
    assert health["last_run_at"] is None


def test_health_endpoint_exposes_rbac_and_reconciler(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    # Force the non-default posture so a hard-coded ``False`` response cannot
    # satisfy the production guard by accident.
    monkeypatch.setattr(settings, "rbac_enabled", True)
    monkeypatch.setattr(
        settings,
        "deepsearch_tracelab_service_secret",
        "configured-receiver-secret",
    )
    monkeypatch.setattr(settings, "deepsearch_webhook_secret", None)

    # No context manager: skip startup events (Qdrant prewarm) — the endpoint
    # needs no startup state.
    resp = TestClient(app).get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["rbac_enabled"] is True
    assert body["deepsearch_receipt_receiver_configured"] is True
    assert set(body["reconciler"]) >= {"enabled", "last_run_at", "last_status"}


@pytest.mark.parametrize(
    ("canonical", "legacy", "expected"),
    [
        (None, None, False),
        (None, "legacy-receiver-secret", True),
        ("canonical-receiver-secret", None, True),
    ],
)
def test_health_reports_receipt_receiver_configuration(
    monkeypatch,
    canonical,
    legacy,
    expected,
):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setattr(settings, "deepsearch_tracelab_service_secret", canonical)
    monkeypatch.setattr(settings, "deepsearch_webhook_secret", legacy)

    response = TestClient(app).get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["deepsearch_receipt_receiver_configured"] is expected
