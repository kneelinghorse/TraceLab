"""Shared pytest fixtures for ingestion pipeline tests."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.pytest_isolation import install as _install_isolation  # noqa: E402

_install_isolation()

# CRITICAL: Force test database to prevent accidental production wipes
# setdefault doesn't override .env values, so we MUST force this
_TEST_DB_URL = "sqlite:///./tests/test_ingestion.db"
_current_db = os.environ.get("DATABASE_URL", "")

# Safety check: refuse to run tests against production databases
if "postgresql" in _current_db.lower() or "rlwy.net" in _current_db.lower():
    raise RuntimeError(
        "REFUSING TO RUN TESTS: DATABASE_URL points to PostgreSQL.\n"
        "Tests would wipe the database! Unset DATABASE_URL or use SQLite for tests."
    )

os.environ["DATABASE_URL"] = _TEST_DB_URL  # Force, don't setdefault
os.environ["ENVIRONMENT"] = "test"
# Must be a full email address: Sprint 55 RBAC-1 removed the
# "<username>@tracelab.local" derivation, so a bare username now raises
# BootstrapIdentityError. Spelling the address out here keeps the seeded test
# user's email byte-identical to what the old derivation produced.
os.environ.setdefault("AUTH_USERNAME", "tracelab-admin@tracelab.local")
os.environ.setdefault("AUTH_PASSWORD", "changeme")
# Mocked synthesis tests must never depend on a developer or CI secret.
os.environ["OPENAI_API_KEY"] = "test"

from sqlalchemy import event  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import (  # noqa: E402
    get_configured_credentials,
    issue_token_response,
)
from app.models.project import Project  # noqa: E402
from app.models.user import User  # noqa: E402


# Register PostgreSQL-only functions for SQLite test compatibility
def _sqlite_jsonb_array_length(v):
    import json

    return len(json.loads(v)) if v else 0


if "sqlite" in str(engine.url):

    @event.listens_for(engine, "connect")
    def _register_sqlite_functions(dbapi_conn, connection_record):
        dbapi_conn.create_function("jsonb_array_length", 1, _sqlite_jsonb_array_length)


pytest_plugins: tuple[str, ...] = ()

_TELEMETRY_PLUGIN_NAME = "cmos_pytest_telemetry_plugin"
_TELEMETRY_PLUGIN_PATH = REPO_ROOT / "rbook" / "scripts" / "pytest_telemetry_plugin.py"

if _TELEMETRY_PLUGIN_PATH.exists():
    _spec = importlib.util.spec_from_file_location(
        _TELEMETRY_PLUGIN_NAME, _TELEMETRY_PLUGIN_PATH
    )
    if _spec and _spec.loader:
        _module = importlib.util.module_from_spec(_spec)
        sys.modules[_TELEMETRY_PLUGIN_NAME] = _module
        _spec.loader.exec_module(_module)
        pytest_plugins = (*pytest_plugins, _TELEMETRY_PLUGIN_NAME)

_COVERAGE_PATH = Path("telemetry/runtime/ingestion_format_coverage.json")


@pytest.fixture(autouse=True)
def _isolate_live_telemetry_receipts(monkeypatch, tmp_path):
    """Keep test events out of the three tracked, live dashboard inputs.

    Their application defaults must stay stable because the metrics aggregator
    reads them. Redirect only these default destinations; explicit test sinks
    and the real telemetry serializer still run normally.
    """
    from app.core import telemetry

    destinations = {
        REPO_ROOT / "telemetry" / "events" / name: tmp_path / name
        for name in (
            "quality-gates.jsonl", "quality-automation.jsonl", "sprint-04-performance.jsonl"
        )
    }
    emit = telemetry.emit_telemetry

    def isolated_emit(*, path, **kwargs):
        destination = destinations.get(path.resolve(), path) if isinstance(path, Path) else path
        return emit(path=destination, **kwargs)

    monkeypatch.setattr(telemetry, "emit_telemetry", isolated_emit)


def _create_all_sqlite_safe(eng):
    """Create all tables, neutralizing PostgreSQL-only computed columns for SQLite."""
    if "sqlite" not in str(eng.url):
        Base.metadata.create_all(bind=eng)
        return
    # Ensure jsonb_array_length is available on all pooled connections
    eng.dispose()
    # Temporarily neutralize Computed columns (SQLite can't handle Postgres syntax)
    _originals = {}
    for table in Base.metadata.sorted_tables:
        for col in list(table.columns):
            if hasattr(col, "computed") and col.computed is not None:
                _originals[(table.fullname, col.name)] = (
                    col.computed,
                    col.nullable,
                )
                col.computed = None
                col.nullable = True
    try:
        Base.metadata.create_all(bind=eng)
    finally:
        for (table_name, col_name), (computed, nullable) in _originals.items():
            table = Base.metadata.tables[table_name]
            table.columns[col_name].computed = computed
            table.columns[col_name].nullable = nullable


@pytest.fixture(autouse=True)
def _reset_auth_rate_limiters():
    """Reset the process-global auth rate limiters before each test (T47.5/T48.7).

    The login and registration limiters are module-global sliding windows shared
    across the whole test run via the TestClient's fixed client IP. Attempts would
    otherwise accumulate across tests within the 60s window and spuriously 429
    unrelated suites. Resetting per test isolates them; each rate-limit test's own
    intra-test loop is unaffected because it runs after setup.
    """
    from app.core.rate_limit import (
        auth_rate_limiter,
        recovery_confirm_limiter,
        recovery_recipient_limiter,
        recovery_request_limiter,
        register_rate_limiter,
    )

    recovery_request_limiter.reset()
    recovery_confirm_limiter.reset()
    recovery_recipient_limiter.reset()
    auth_rate_limiter.reset()
    register_rate_limiter.reset()
    yield


@pytest.fixture(autouse=True)
def reset_database_and_reports(request):
    """Reset the SQLite database and coverage artifact before each test.

    This fixture is skipped for tests in tests/mcp/ since those don't need DB.
    """
    # Skip for MCP tests and unit tests that don't need database reset
    # Also skip for tests that rely on existing schema (created via Alembic)
    test_path = str(request.fspath)
    skip_patterns = [
        "mcp",
        "tests/unit",
        "test_deepsearch_client",
        "test_auto_ingest",
        "test_auto_report",
        "test_reprocess_embeddings",
        "test_pedr_relational",
        "test_qdrant_prewarm",
        "test_pedr_enhancements",
        "test_pedr_unified_search",
        "test_rag_service",
        "test_pedr_semantic_protocol",
        "test_pedr_manifest_transformer",
        "test_pedr_search_api",
        "test_edge_materialization",
        "test_graph_layer",
        "test_graph_search",
        "test_graph_rag",
        "test_evidence_auto_linking",
    ]
    # The RAG unit module also contains an authenticated API test. It needs its
    # own user table, even when no earlier suite happened to create one.
    needs_auth_database = request.node.name == "test_rag_search_endpoint"
    if not needs_auth_database and any(pattern in test_path for pattern in skip_patterns):
        yield
        return

    Base.metadata.drop_all(bind=engine)
    _create_all_sqlite_safe(engine)
    # Seed a test user so API key operations can resolve user UUID
    _seed_session = SessionLocal()
    try:
        creds = get_configured_credentials()
        _seed_session.add(
            User(
                email=get_seed_user_email(),
                display_name=creds.username,
                password_hash=creds.password_hash,
                role="admin",
            )
        )
        _seed_session.commit()
    finally:
        _seed_session.close()
    original_bytes = None
    if _COVERAGE_PATH.exists():
        original_bytes = _COVERAGE_PATH.read_bytes()
        _COVERAGE_PATH.unlink()
    yield
    if original_bytes is not None:
        _COVERAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _COVERAGE_PATH.write_bytes(original_bytes)
    elif _COVERAGE_PATH.exists():
        _COVERAGE_PATH.unlink()


@pytest.fixture
def db_session():
    """Provide a transactional database session for tests."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    finally:
        session.close()


@pytest.fixture
def project(db_session):
    """Create a project record for ingestion scenarios."""
    instance = Project(name="TraceLab Test Project", description="Pipeline validation")
    db_session.add(instance)
    db_session.commit()
    db_session.refresh(instance)
    return instance


def get_seed_user_email() -> str:
    """Return the seed user's email address for test login.

    Delegates to the runtime helper so the tests and the app cannot drift: this
    used to carry its own copy of the "<username>@tracelab.local" derivation,
    which is exactly the duplication that let the fabricated production owner go
    unnoticed (Sprint 55 RBAC-1).
    """
    from app.services.ownership import bootstrap_owner_email

    return bootstrap_owner_email()


@pytest.fixture(scope="session")
def _auth_token():
    """One signed-in token for the whole run."""
    credentials = get_configured_credentials()
    return issue_token_response(credentials)["access_token"]


@pytest.fixture
def auth_headers(_auth_token):
    """Provide Authorization header for API tests.

    Each test gets its own dict. When this was one dict for the whole run, a test that
    gave it to ``TestClient(app, headers=...)`` changed it for every later test:
    Starlette adds a default ``user-agent`` to the dict it is handed.
    """
    return {"Authorization": f"Bearer {_auth_token}"}
