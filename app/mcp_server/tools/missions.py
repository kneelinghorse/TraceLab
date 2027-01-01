"""MCP tools for mission management.

Provides tools for creating, listing, getting, submitting, and checking
status of missions in TraceLab.

T41.7 NOTE (sprint-41) — Python MCP intentionally left flat
-----------------------------------------------------------
The TS MCP package at ``packages/tracelab-mcp`` was refactored to 7
action-clustered tools (``tracelab_mission`` etc.) in sprint-41. This
Python MCP server is **production-dark** — Railway runs FastAPI, not
``python -m app.mcp_server`` — so the cluster refactor only landed on
the TS side. If/when the Python server gains a production caller, mirror
the TS cluster shape here. See ``rbook/contracts/mission-authoring-contract.md``
("Two MCP serialization surfaces") for context.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import quote
from uuid import UUID

from mcp.server import Server
from mcp.types import TextContent, Tool

from app.core.config import settings
from app.core.database import get_db
from app.schemas.mission import MissionCreate, MissionUpdate
from app.services.deepsearch_client import (
    DeepSearchClient,
    DeepSearchClientError,
    DeepSearchConfigurationError,
)
from app.services.mission_linter import lint_mission_for_submit
from app.services.mission_service import (
    MissionNotFoundError,
    MissionService,
    MissionSubmissionStateError,
    MissionValidationError,
    validate_mission_submission_state,
)

logger = logging.getLogger(__name__)

# Module-level service instance
_mission_service = MissionService()


# T41.4 — bytes above which `_serialize_mission` will summarize (rather than
# emit) the heavy blob fields in slim mode. The OODS-FIGMA-HOST-01 trigger
# mission's execution_metadata weighs ~16KB on its own; that's well past
# transports tuned for short MCP responses, hence the trim.
_LARGE_BLOB_THRESHOLD_BYTES = 5_000


def _mission_url(mission_id: UUID | str | None) -> str | None:
    """Link to the canonical browser route using the resolved record identity."""
    if mission_id is None:
        return None
    return f"{settings.frontend_url.rstrip('/')}/missions/{quote(str(mission_id), safe='')}"


def _summarize_blob(value: Any, *, field_name: str) -> dict[str, Any]:
    """Build the stub a trimmed heavy-blob field is replaced with.

    Carries enough metadata for the agent to (a) know the blob exists,
    (b) see roughly how big it is, and (c) know how to fetch the full
    value, without forcing the agent to guess at the schema.
    """
    serialized = json.dumps(value, default=str)
    return {
        "_trimmed": True,
        "field": field_name,
        "byte_size": len(serialized.encode("utf-8")),
        "hint": "Pass include_execution_metadata=true to get_mission to fetch the full payload.",
    }


def _serialize_mission(mission, *, slim: bool = True) -> dict[str, Any]:
    """Serialize a Mission ORM object to a dictionary.

    Mirrors app/api/v1/missions.py::_to_response so MCP clients see the same
    field set as REST clients. Handles UUID and datetime serialization for
    JSON output.

    Args:
        mission: Mission ORM instance.
        slim: When True (default), heavy-blob fields (`execution_metadata`,
            `result_protocol`, `result_markdown`) larger than
            `_LARGE_BLOB_THRESHOLD_BYTES` are replaced with summary stubs to
            keep the response under MCP transport limits. When False, the
            full payload is returned unchanged. T41.4 default-slim with
            opt-in full via the `include_execution_metadata` tool param.
    """
    # constraints fallback: T40.1 promoted constraints out of context into its
    # own column. Old missions only have it inside context; mirror the REST
    # behavior at app/api/v1/missions.py:64-68 so DS readers stay consistent.
    resolved_constraints = mission.constraints
    if resolved_constraints is None and isinstance(mission.context, dict):
        legacy = mission.context.get("constraints")
        if legacy:
            resolved_constraints = legacy

    execution_metadata = mission.execution_metadata or {}
    result_protocol = mission.result_protocol
    result_markdown = mission.result_markdown

    if slim:
        if execution_metadata:
            serialized = json.dumps(execution_metadata, default=str)
            if len(serialized.encode("utf-8")) > _LARGE_BLOB_THRESHOLD_BYTES:
                execution_metadata = _summarize_blob(
                    mission.execution_metadata, field_name="execution_metadata"
                )

        if result_protocol:
            serialized = json.dumps(result_protocol, default=str)
            if len(serialized.encode("utf-8")) > _LARGE_BLOB_THRESHOLD_BYTES:
                result_protocol = _summarize_blob(
                    mission.result_protocol, field_name="result_protocol"
                )

        if result_markdown and len(
            result_markdown.encode("utf-8")
        ) > _LARGE_BLOB_THRESHOLD_BYTES:
            preview = result_markdown[:500]
            result_markdown = {
                "_trimmed": True,
                "field": "result_markdown",
                "byte_size": len(mission.result_markdown.encode("utf-8")),
                "preview": preview + ("..." if len(mission.result_markdown) > 500 else ""),
                "hint": "Pass include_execution_metadata=true to get_mission to fetch the full markdown.",
            }

    return {
        "id": str(mission.id) if mission.id else None,
        "url": _mission_url(mission.id),
        "project_id": str(mission.project_id) if mission.project_id else None,
        "project_name": mission.project.name
        if getattr(mission, "project", None)
        else None,
        "mission_id": mission.mission_id,
        "title": mission.title,
        "objective": mission.objective,
        "success_criteria": mission.success_criteria or [],
        "context": mission.context or {},
        "deliverables": mission.deliverables or [],
        "research_phases": mission.research_phases or {},
        "tags": mission.tags or [],
        "metadata": mission.mission_metadata or {},
        # Mission-authoring fields (T40.1/T40.2). Mirror MissionResponse so
        # MCP agents can see the full mission shape REST already returns.
        "background": mission.background,
        "focus": mission.focus,
        "references": mission.references,
        "required_entities": mission.required_entities,
        "excluded_entities": mission.excluded_entities,
        "expected_output_schema": mission.expected_output_schema,
        "coverage_thresholds": mission.coverage_thresholds,
        "validation_thresholds": mission.validation_thresholds,
        "deliverable_format": mission.deliverable_format,
        "max_loops": mission.max_loops,
        "min_loops": mission.min_loops,
        "constraints": resolved_constraints,
        "status": mission.status,
        "queued_at": mission.queued_at.isoformat() if mission.queued_at else None,
        "started_at": mission.started_at.isoformat() if mission.started_at else None,
        "completed_at": mission.completed_at.isoformat()
        if mission.completed_at
        else None,
        "deepsearch_job_id": mission.deepsearch_job_id,
        # Heavy-blob fields go through the slim-mode trim above; emit the
        # locally-computed values rather than the raw mission attrs.
        "execution_metadata": execution_metadata,
        "result_document_ids": [str(d) for d in (mission.result_document_ids or [])],
        "result_report_id": str(mission.result_report_id)
        if mission.result_report_id
        else None,
        "result_markdown": result_markdown,
        "result_protocol": result_protocol,
        "error_message": mission.error_message,
        "created_at": mission.created_at.isoformat() if mission.created_at else None,
        "updated_at": mission.updated_at.isoformat() if mission.updated_at else None,
        "created_by": mission.created_by,
    }


# Tool definitions for MCP server registration
MISSION_TOOLS: list[Tool] = [
    Tool(
        name="create_mission",
        description="Create a new mission in TraceLab for research tracking or DeepSearch execution.",
        inputSchema={
            "type": "object",
            "properties": {
                "mission_id": {
                    "type": "string",
                    "description": "Human-readable mission identifier (e.g., 'B16.1', 'research-001')",
                    "minLength": 1,
                    "maxLength": 50,
                },
                "title": {
                    "type": "string",
                    "description": "Mission title (3-255 characters)",
                    "minLength": 3,
                    "maxLength": 255,
                },
                "objective": {
                    "type": "string",
                    "description": "What this mission aims to achieve (minimum 10 characters)",
                    "minLength": 10,
                },
                "success_criteria": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of measurable success conditions (at least 1 required)",
                    "minItems": 1,
                },
                "project_id": {
                    "type": "string",
                    "description": (
                        "UUID of the project to associate this mission with. "
                        "Required as of T41.6 (sprint-41) — orphan missions "
                        "(no project) cannot be created. Use list_projects to "
                        "find a valid project_id if you don't have one."
                    ),
                },
                "references": {
                    "type": "array", "items": {"type": "object"},
                    "description": "Reference seeds with exact URL and optional title; scope lives in context.authored_scope.",
                },
                "context": {
                    "type": "object",
                    "description": "Additional context for the mission (optional)",
                },
                "deliverables": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Expected deliverables (optional)",
                },
                "expected_output_schema": {
                    "type": "object",
                    "description": (
                        "One output descriptor, not raw JSON Schema. Preview requires "
                        "nonempty kind, title and format. Example: "
                        '{"kind":"report","title":"Research summary","format":"markdown",'
                        '"required_sections":["Executive summary","Evidence","Limitations"]}'
                    ),
                },
                "research_phases": {
                    "type": "object",
                    "description": "Research phase configuration (optional)",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Tags for categorization (optional)",
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "normal", "high", "critical"],
                    "default": "normal",
                    "description": "Mission priority (optional)",
                },
                "max_loops": {
                    "type": "integer",
                    "default": 3,
                    "minimum": 1,
                    "maximum": 10,
                    "description": "Maximum DeepSearch iteration loops (optional)",
                },
            },
            "required": [
                "mission_id",
                "title",
                "objective",
                "success_criteria",
                "project_id",
            ],
        },
    ),
    Tool(
        name="list_missions",
        description=(
            "List missions with optional filtering by project and status. Returns "
            "paginated results in slim form — heavy execution blobs are always "
            "summarized for list responses regardless of mission size. Use "
            "get_mission(include_execution_metadata=true) for full per-mission detail."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "project_id": {
                    "type": "string",
                    "description": "Filter by project UUID (optional)",
                },
                "status": {
                    "type": "string",
                    "enum": [
                        "draft",
                        "queued",
                        "in_progress",
                        "completed",
                        "blocked",
                        "cancelled",
                    ],
                    "description": "Filter by mission status (optional)",
                },
                "page": {
                    "type": "integer",
                    "default": 1,
                    "minimum": 1,
                    "description": "Page number (1-indexed)",
                },
                "page_size": {
                    "type": "integer",
                    "default": 20,
                    "minimum": 1,
                    "maximum": 100,
                    "description": "Results per page (1-100)",
                },
            },
        },
    ),
    Tool(
        name="get_mission",
        description=(
            "Get full details of a specific mission including results if available. "
            "By default heavy execution-time blobs (execution_metadata, "
            "result_protocol, result_markdown) over ~5KB are summarized to keep "
            "the response under MCP transport limits — pass "
            "include_execution_metadata=true to fetch the full payload."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "mission_id": {
                    "type": "string",
                    "description": "The mission's human-readable ID (e.g., 'B16.1') or UUID",
                },
                "include_execution_metadata": {
                    "type": "boolean",
                    "default": False,
                    "description": (
                        "When true, return the full execution_metadata, result_protocol, "
                        "and result_markdown values without size-based summarization. "
                        "Use sparingly — completed missions can carry tens of KB of "
                        "execution telemetry. Default: false (slim)."
                    ),
                },
            },
            "required": ["mission_id"],
        },
    ),
    Tool(
        name="submit_mission",
        description="Submit a mission for DeepSearch execution. The mission must have valid success_criteria.",
        inputSchema={
            "type": "object",
            "properties": {
                "mission_id": {
                    "type": "string",
                    "description": "The mission's human-readable ID (e.g., 'B16.1') or UUID",
                },
            },
            "required": ["mission_id"],
        },
    ),
    Tool(
        name="get_mission_status",
        description="Get the current status and progress of a mission, including results if completed.",
        inputSchema={
            "type": "object",
            "properties": {
                "mission_id": {
                    "type": "string",
                    "description": "The mission's human-readable ID (e.g., 'B16.1') or UUID",
                },
            },
            "required": ["mission_id"],
        },
    ),
]


def _get_mission_by_id_or_mission_id(db, mission_id_str: str):
    """Look up a mission by UUID or human-readable mission_id."""
    # Try as UUID first
    try:
        uuid_val = UUID(mission_id_str)
        return _mission_service.get_mission(db, uuid_val)
    except (ValueError, MissionNotFoundError):
        pass

    # Try as human-readable mission_id
    return _mission_service.get_mission_by_mission_id(db, mission_id_str)


async def handle_create_mission(arguments: dict[str, Any]) -> list[TextContent]:
    """Handle the create_mission tool call."""
    try:
        # T41.6: project_id is required at create. Fail fast with an
        # actionable error message before Pydantic raises a structured
        # field-validation error (which is harder for agents to act on).
        raw_project_id = arguments.get("project_id")
        if not raw_project_id:
            return [
                TextContent(
                    type="text",
                    text=json.dumps(
                        {
                            "error": "project_id is required",
                            "message": (
                                "Mission cannot be created without a project. "
                                "Use list_projects to find a valid project_id "
                                "or create_project to add a new one first."
                            ),
                        }
                    ),
                )
            ]
        project_id = UUID(raw_project_id)

        # Build metadata with priority and max_loops
        metadata = {}
        if arguments.get("priority"):
            metadata["priority"] = arguments["priority"]
        if arguments.get("max_loops"):
            metadata["max_loops"] = arguments["max_loops"]

        # Create the mission
        create_data = MissionCreate(
            mission_id=arguments["mission_id"],
            title=arguments["title"],
            objective=arguments["objective"],
            success_criteria=arguments["success_criteria"],
            project_id=project_id,
            context=arguments.get("context", {}),
            references=arguments.get("references"),
            deliverables=arguments.get("deliverables", []),
            expected_output_schema=arguments.get("expected_output_schema"),
            research_phases=arguments.get("research_phases", {}),
            tags=arguments.get("tags", []),
            metadata=metadata,
            status="draft",
            created_by="mcp-tool",
        )

        # Get a database session
        db = next(get_db())
        try:
            # This server has no signed-in caller to name, so the writer is recorded as unknown.
            mission = _mission_service.create_mission(db, create_data, writer=None)
            result = _serialize_mission(mission)
            return [TextContent(type="text", text=json.dumps(result, indent=2))]
        finally:
            db.close()

    except MissionValidationError as e:
        return [TextContent(type="text", text=json.dumps({"error": str(e)}))]
    except Exception as e:
        logger.exception("Error creating mission")
        return [
            TextContent(
                type="text",
                text=json.dumps({"error": f"Failed to create mission: {str(e)}"}),
            )
        ]


async def handle_list_missions(arguments: dict[str, Any]) -> list[TextContent]:
    """Handle the list_missions tool call."""

    try:
        project_id = None
        if arguments.get("project_id"):
            project_id = UUID(arguments["project_id"])

        page = arguments.get("page", 1)
        page_size = arguments.get("page_size", 20)
        status = arguments.get("status")

        db = next(get_db())
        try:
            missions, pagination = _mission_service.list_missions(
                db,
                page=page,
                page_size=page_size,
                status=status,
                project_id=project_id,
            )

            # T41.4: list is always slim — N×full was the original payload-bomb
            # case. Agents who need full detail per mission call get_mission
            # individually with include_execution_metadata=true.
            result = {
                "data": [_serialize_mission(m, slim=True) for m in missions],
                "pagination": {
                    "page": pagination.page,
                    "page_size": pagination.page_size,
                    "total": pagination.total,
                    "pages": pagination.pages,
                },
            }
            return [TextContent(type="text", text=json.dumps(result, indent=2))]
        finally:
            db.close()

    except MissionValidationError as e:
        return [TextContent(type="text", text=json.dumps({"error": str(e)}))]
    except Exception as e:
        logger.exception("Error listing missions")
        return [
            TextContent(
                type="text",
                text=json.dumps({"error": f"Failed to list missions: {str(e)}"}),
            )
        ]


async def handle_get_mission(arguments: dict[str, Any]) -> list[TextContent]:
    """Handle the get_mission tool call."""

    try:
        mission_id = arguments["mission_id"]
        # T41.4: slim by default; opt into full payload via the explicit flag.
        slim = not bool(arguments.get("include_execution_metadata", False))

        db = next(get_db())
        try:
            mission = _get_mission_by_id_or_mission_id(db, mission_id)
            result = _serialize_mission(mission, slim=slim)
            return [TextContent(type="text", text=json.dumps(result, indent=2))]
        finally:
            db.close()

    except MissionNotFoundError as e:
        return [TextContent(type="text", text=json.dumps({"error": str(e)}))]
    except Exception as e:
        logger.exception("Error getting mission")
        return [
            TextContent(
                type="text",
                text=json.dumps({"error": f"Failed to get mission: {str(e)}"}),
            )
        ]


async def handle_submit_mission(arguments: dict[str, Any]) -> list[TextContent]:
    """Handle the submit_mission tool call.

    Supports two modes (controlled by DEEPSEARCH_MODE env var):
    - "worker": Just sets status='queued', DeepSearch worker polls DB (Railway prod)
    - "http": POSTs to DeepSearch API with callback URL (local dev)

    This tool:
    1. Fetches the mission from TraceLab
    2. Validates project_id is set (missions must be associated with a project)
    3. Validates success_criteria is not empty
    4. Requires a pristine draft (one mission = one fenced execution)
    5. Worker mode: Sets status='queued' for worker to pick up
       HTTP mode: POSTs to DeepSearch /missions/execute
    6. Returns job info
    """
    try:
        mission_id = arguments["mission_id"]

        db = next(get_db())
        try:
            # 1. Fetch the mission
            mission = _get_mission_by_id_or_mission_id(db, mission_id)

            # 2. Validate project_id is set
            if not mission.project_id:
                return [
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {
                                "message": "Mission must have project_id set before submission.",
                                "mission_id": mission.mission_id,
                                "uuid": str(mission.id),
                                "suggestion": f"Use PATCH /api/v1/missions/{mission.id} to set project_id first.",
                            }
                        ),
                    )
                ]

            # 3. Validate success_criteria
            if not mission.success_criteria or len(mission.success_criteria) == 0:
                return [
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {
                                "message": "Mission must have at least one success criterion before submission.",
                                "mission_id": mission.mission_id,
                                "uuid": str(mission.id),
                                "suggestion": f"Use PATCH /api/v1/missions/{mission.id} to add success_criteria.",
                            }
                        ),
                    )
                ]

            # 4. Enforce the same one-mission/one-run boundary as REST.
            try:
                validate_mission_submission_state(mission)
            except MissionSubmissionStateError as exc:
                detail = {
                    "message": str(exc),
                    "mission_id": mission.mission_id,
                    "uuid": str(mission.id),
                    "current_status": mission.status,
                    "deepsearch_job_id": mission.deepsearch_job_id,
                }
                if exc.suggestion:
                    detail["suggestion"] = exc.suggestion
                return [
                    TextContent(
                        type="text",
                        text=json.dumps(detail),
                    )
                ]

            # Preserve the legacy server's submit behavior; expose soft warnings
            # without introducing a new hard gate on its production-dark path.
            lint_warnings = lint_mission_for_submit(mission).warnings

            # 5. Check mode: worker (DB polling) or http (API calls)
            deepsearch_mode = getattr(settings, "deepsearch_mode", "worker").lower()

            if deepsearch_mode == "http":
                # HTTP mode: POST to DeepSearch API (for local dev)
                base_url = (
                    getattr(settings, "api_base_url", None) or "http://localhost:8000"
                )
                callback_url = f"{base_url}/api/v1/webhooks/deepsearch"

                try:
                    client = DeepSearchClient()
                    response = await client.execute_mission(
                        mission_id=mission.mission_id,
                        title=mission.title,
                        objective=mission.objective,
                        success_criteria=mission.success_criteria,
                        callback_url=callback_url,
                        context=mission.context or {},
                        deliverables=mission.deliverables or [],
                        research_phases=mission.research_phases or {},
                        metadata=mission.mission_metadata or {},
                    )
                    job_id = response.job_id
                    logger.info(
                        "Mission %s submitted to DeepSearch via HTTP, job_id=%s",
                        mission.mission_id,
                        job_id,
                    )
                except DeepSearchConfigurationError as e:
                    return [
                        TextContent(
                            type="text",
                            text=json.dumps(
                                {
                                    "error": f"DeepSearch not configured: {e}",
                                    "mission_id": mission.mission_id,
                                    "hint": "Set DEEPSEARCH_API_URL and DEEPSEARCH_API_KEY, or use DEEPSEARCH_MODE=worker",
                                }
                            ),
                        )
                    ]
                except DeepSearchClientError as e:
                    logger.error("DeepSearch HTTP submission failed: %s", e)
                    return [
                        TextContent(
                            type="text",
                            text=json.dumps(
                                {
                                    "error": f"DeepSearch submission failed: {e}",
                                    "mission_id": mission.mission_id,
                                    "error_code": getattr(e, "error_code", None),
                                    "status_code": getattr(e, "status_code", None),
                                }
                            ),
                        )
                    ]

                # Update with job_id from HTTP response
                update_data = MissionUpdate(
                    status="queued",
                    deepsearch_job_id=job_id,
                )
                message = "Mission submitted to DeepSearch via HTTP."
            else:
                # Worker mode: Just set status to queued, worker will pick it up
                job_id = None  # Worker will set its own job_id
                update_data = MissionUpdate(status="queued")
                message = "Mission queued for DeepSearch worker."
                logger.info(
                    "Mission %s queued for DeepSearch worker pickup",
                    mission.mission_id,
                )

            # 6. Update mission status
            updated_mission = _mission_service.update_mission(
                db, mission.id, update_data
            )

            result = {
                "status": "queued",
                "mode": deepsearch_mode,
                "mission_id": updated_mission.mission_id,
                "uuid": str(updated_mission.id),
                "url": _mission_url(updated_mission.id),
                "message": message,
                "warnings": [warning.to_dict() for warning in lint_warnings],
            }
            if job_id:
                result["job_id"] = job_id
            return [TextContent(type="text", text=json.dumps(result, indent=2))]

        finally:
            db.close()

    except MissionNotFoundError as e:
        return [TextContent(type="text", text=json.dumps({"error": str(e)}))]
    except Exception as e:
        logger.exception("Error submitting mission")
        return [
            TextContent(
                type="text",
                text=json.dumps({"error": f"Failed to submit mission: {str(e)}"}),
            )
        ]


async def handle_get_mission_status(arguments: dict[str, Any]) -> list[TextContent]:
    """Handle the get_mission_status tool call.

    Returns:
    - status: Current mission status
    - progress: Execution progress information
    - results: If completed, includes document IDs, report ID, and markdown
    """
    try:
        mission_id = arguments["mission_id"]

        db = next(get_db())
        try:
            mission = _get_mission_by_id_or_mission_id(db, mission_id)

            # Build status response
            result = {
                "mission_id": mission.mission_id,
                "uuid": str(mission.id),
                "url": _mission_url(mission.id),
                "status": mission.status,
                "deepsearch_job_id": mission.deepsearch_job_id,
                "timestamps": {
                    "created_at": mission.created_at.isoformat()
                    if mission.created_at
                    else None,
                    "queued_at": mission.queued_at.isoformat()
                    if mission.queued_at
                    else None,
                    "started_at": mission.started_at.isoformat()
                    if mission.started_at
                    else None,
                    "completed_at": mission.completed_at.isoformat()
                    if mission.completed_at
                    else None,
                },
            }

            # Add execution metadata if available
            if mission.execution_metadata:
                result["execution_metadata"] = mission.execution_metadata

            # Add error message if blocked/failed
            if mission.error_message:
                result["error_message"] = mission.error_message

            # Add results if completed
            if mission.status == "completed":
                result["results"] = {
                    "document_ids": [
                        str(d) for d in (mission.result_document_ids or [])
                    ],
                    "report_id": str(mission.result_report_id)
                    if mission.result_report_id
                    else None,
                    "has_markdown": bool(mission.result_markdown),
                    "has_protocol": bool(mission.result_protocol),
                }
                if mission.result_markdown:
                    # Include first 500 chars of markdown as preview
                    result["results"]["markdown_preview"] = mission.result_markdown[
                        :500
                    ]
                    if len(mission.result_markdown) > 500:
                        result["results"]["markdown_preview"] += "..."

            return [TextContent(type="text", text=json.dumps(result, indent=2))]

        finally:
            db.close()

    except MissionNotFoundError as e:
        return [TextContent(type="text", text=json.dumps({"error": str(e)}))]
    except Exception as e:
        logger.exception("Error getting mission status")
        return [
            TextContent(
                type="text",
                text=json.dumps({"error": f"Failed to get mission status: {str(e)}"}),
            )
        ]


# Handler dispatch map
TOOL_HANDLERS = {
    "create_mission": handle_create_mission,
    "list_missions": handle_list_missions,
    "get_mission": handle_get_mission,
    "submit_mission": handle_submit_mission,
    "get_mission_status": handle_get_mission_status,
}


def register_mission_tools(server: Server) -> None:
    """Register all mission management tools with the MCP server."""

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return MISSION_TOOLS

    # validate_input=False: the handlers do their own checking and answer with their
    # own guidance. The SDK's schema check would answer first with a different error,
    # and would refuse the validation_failed status the service accepts.
    @server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        handler = TOOL_HANDLERS.get(name)
        if handler is None:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
        return await handler(arguments)
