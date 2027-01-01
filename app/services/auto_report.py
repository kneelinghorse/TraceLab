"""Auto-report service for creating reports from DeepSearch result protocols.

Automatically creates a Report from result_protocol when a mission completes,
linking it to the mission and associating sources from ingested document chunks.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.attribution import SERVER_WRITER, written_by
from app.models.chunk import DocumentChunk
from app.models.mission import Mission
from app.models.report import Report, ReportSource
from app.services.ownership import project_owner_workspace

logger = logging.getLogger(__name__)

AUTO_REPORT_FORMAT_MARKER = "[tracelab-auto-report:v2]"
AUTO_REPORT_PROMPT_PREFIX = "Auto-generated from mission "
LEGACY_AUTO_REPORT_HEADER_PREFIX = "# Research: "
LEGACY_AUTO_REPORT_CHECKPOINT_LINE = "\n- [ ] Checkpoint\n"
LEGACY_AUTO_REPORT_FOOTER_PREFIX = (
    "\n---\n*Generated automatically from DeepSearch results at "
)
LEGACY_AUTO_REPORT_FOOTER_SUFFIX = "Z*"


AutoReportErrorCategory = Literal[
    "empty_protocol",
    "missing_project",
    "unexpected_report_error",
]
AUTO_REPORT_ERROR_CATEGORIES = frozenset(
    {"empty_protocol", "missing_project", "unexpected_report_error"}
)


class AutoReportError(RuntimeError):
    """Raised when auto-report creation fails with a bounded public category."""

    def __init__(
        self,
        message: str,
        *,
        category: AutoReportErrorCategory = "unexpected_report_error",
    ) -> None:
        if category not in AUTO_REPORT_ERROR_CATEGORIES:
            raise ValueError(f"Unsupported auto-report error category: {category}")
        super().__init__(message)
        self.category = category


def legacy_auto_report_prompt(mission_id: str) -> str:
    """Return the exact prompt written by the pre-v2 auto-report formatter."""
    return f"{AUTO_REPORT_PROMPT_PREFIX}{mission_id}"


def auto_report_prompt(mission_id: str) -> str:
    """Return the versioned provenance marker for newly formatted reports."""
    return f"{legacy_auto_report_prompt(mission_id)} {AUTO_REPORT_FORMAT_MARKER}"


def protocol_uses_current_report_shape(protocol: object) -> bool:
    """Return whether a protocol contains the active synthesis report fields."""
    if not isinstance(protocol, dict):
        return False
    synthesis = protocol.get("synthesis")
    return isinstance(synthesis, dict) and (
        synthesis.get("key_insights") is not None
        or synthesis.get("recommendations") is not None
    )


def is_legacy_auto_generated_draft(report: Report, mission: Mission) -> bool:
    """Return whether a linked report is safe for an in-place v2 repair."""
    expected_header = f"{LEGACY_AUTO_REPORT_HEADER_PREFIX}{mission.title}\n\n"
    return (
        mission.result_report_id == report.id
        and report.project_id == mission.project_id
        and report.report_type == "markdown"
        and report.status == "draft"
        and report.prompt == legacy_auto_report_prompt(mission.mission_id)
        and report.content.startswith(expected_header)
        and LEGACY_AUTO_REPORT_CHECKPOINT_LINE in report.content
        and LEGACY_AUTO_REPORT_FOOTER_PREFIX in report.content
        and report.content.endswith(LEGACY_AUTO_REPORT_FOOTER_SUFFIX)
    )


def is_server_written_copy(report: Report, mission: Mission) -> bool:
    """Return whether ``report`` is the copy the server itself wrote for ``mission``.

    It is known by two things together: the mission links to the report, and the
    report's prompt holds the marker the server writes for that mission (either
    format). The report's origin does not tell: a report that a caller linked to
    a mission by hand carries the same origin, and that one is the caller's text.
    """
    return (
        mission.result_report_id is not None
        and mission.result_report_id == report.id
        and report.prompt
        in (
            auto_report_prompt(mission.mission_id),
            legacy_auto_report_prompt(mission.mission_id),
        )
    )


def mission_report_text(report: Report, mission: Mission | None) -> str:
    """Return the text a reader of ``report`` gets.

    The server's own copy stores a short shell rendered from the protocol, while
    the mission's result text is the report itself. So for that copy the result
    text is returned, when the mission has one. Every other report, and the copy
    of a mission with no result text, returns what is stored. ``mission`` is the
    mission linked to the report, or None when the reader may not read it.
    """
    if mission is not None and is_server_written_copy(report, mission):
        result = mission.result_markdown
        if result and result.strip():
            return result
    return report.content


def format_protocol_to_markdown(protocol: dict[str, Any], mission_title: str) -> str:
    """Format a result_protocol into readable markdown content.

    Args:
        protocol: The result_protocol dict from DeepSearch
        mission_title: The mission title for the header

    Returns:
        Formatted markdown string
    """
    lines: list[str] = []

    # Header
    lines.append(f"# Research: {mission_title}")
    lines.append("")

    # Synthesis / Summary
    if "synthesis" in protocol:
        synthesis = protocol["synthesis"]
        if isinstance(synthesis, str):
            lines.append("## Summary")
            lines.append("")
            lines.append(synthesis)
            lines.append("")
        elif isinstance(synthesis, dict):
            if synthesis.get("summary"):
                lines.append("## Summary")
                lines.append("")
                lines.append(synthesis["summary"])
                lines.append("")
            if synthesis.get("key_findings"):
                lines.append("### Key Findings")
                lines.append("")
                for finding in synthesis["key_findings"]:
                    if isinstance(finding, str):
                        lines.append(f"- {finding}")
                    elif isinstance(finding, dict):
                        lines.append(
                            f"- **{finding.get('title', 'Finding')}**: {finding.get('description', '')}"
                        )
                lines.append("")
            if synthesis.get("key_insights"):
                lines.append("### Key Insights")
                lines.append("")
                for insight in synthesis["key_insights"]:
                    if isinstance(insight, str):
                        lines.append(f"- {insight}")
                lines.append("")
            if synthesis.get("recommendations"):
                lines.append("### Recommendations")
                lines.append("")
                for recommendation in synthesis["recommendations"]:
                    if isinstance(recommendation, str):
                        lines.append(f"- {recommendation}")
                lines.append("")

    # Findings section
    if "findings" in protocol:
        lines.append("## Findings")
        lines.append("")
        for i, finding in enumerate(protocol["findings"], 1):
            if isinstance(finding, str):
                lines.append(f"{i}. {finding}")
            elif isinstance(finding, dict):
                title = finding.get("title", f"Finding {i}")
                desc = finding.get("description", finding.get("content", ""))
                confidence = finding.get("confidence")
                lines.append(f"### {title}")
                if confidence:
                    lines.append(f"*Confidence: {confidence:.0%}*")
                lines.append("")
                lines.append(desc)
                lines.append("")

    # Sources section
    if "sources" in protocol:
        lines.append("## Sources")
        lines.append("")
        for source in protocol["sources"]:
            if isinstance(source, str):
                lines.append(f"- {source}")
            elif isinstance(source, dict):
                url = source.get("url", source.get("link", ""))
                title = source.get("title", url)
                relevance = source.get("relevance")
                entry = f"- [{title}]({url})" if url else f"- {title}"
                if relevance:
                    entry += f" *(relevance: {relevance:.0%})*"
                lines.append(entry)
        lines.append("")

    # Quality checkpoints
    if "quality_checkpoints" in protocol:
        lines.append("## Quality Checkpoints")
        lines.append("")
        for checkpoint in protocol["quality_checkpoints"]:
            if isinstance(checkpoint, str):
                lines.append(f"- [x] {checkpoint}")
            elif isinstance(checkpoint, dict):
                name = checkpoint.get("name") or checkpoint.get("gate") or "Checkpoint"
                raw_status = checkpoint.get("status", "passed")
                status = raw_status.casefold() if isinstance(raw_status, str) else ""
                icon = "[x]" if status in {"pass", "passed"} else "[ ]"
                suffix = ""
                if status in {"skip", "skipped"}:
                    suffix = " *(skipped)*"
                elif status in {"fail", "failed"}:
                    suffix = " *(failed)*"
                lines.append(f"- {icon} {name}{suffix}")
        lines.append("")

    # Raw protocol data as fallback
    if not any(key in protocol for key in ("synthesis", "findings", "sources")):
        # No standard structure, dump as readable format
        lines.append("## Protocol Data")
        lines.append("")
        lines.append("```json")
        import json

        lines.append(json.dumps(protocol, indent=2))
        lines.append("```")
        lines.append("")

    # Metadata footer
    lines.append("---")
    lines.append(
        f"*Generated automatically from DeepSearch results at {datetime.utcnow().isoformat()}Z*"
    )

    return "\n".join(lines)


def get_document_chunks(
    db: Session, document_id: UUID, limit: int = 10
) -> list[DocumentChunk]:
    """Get chunks from a document for source linking.

    Args:
        db: Database session
        document_id: Document UUID
        limit: Maximum number of chunks to return

    Returns:
        List of DocumentChunk objects
    """
    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == str(document_id))
        .order_by(DocumentChunk.chunk_index)
        .limit(limit)
        .all()
    )
    return chunks


def create_report_from_protocol(
    db: Session,
    mission: Mission,
    protocol: dict[str, Any],
) -> Report:
    """Create a Report from result_protocol when mission completes.

    Creates a report with:
    - Title derived from mission title
    - Content formatted from protocol
    - Sources linked to ingested document chunks
    - Status: draft (user can finalize)

    Args:
        db: Database session
        mission: The completed mission with result_protocol
        protocol: The result_protocol dict

    Returns:
        The created Report

    Raises:
        AutoReportError: If report creation fails
    """
    if not protocol:
        raise AutoReportError(
            "No protocol data to create report from",
            category="empty_protocol",
        )

    if not mission.project_id:
        raise AutoReportError(
            f"Mission {mission.mission_id} has no project_id",
            category="missing_project",
        )

    logger.info(
        "Creating auto-report for mission %s",
        mission.mission_id,
    )

    # Format protocol to markdown
    content = format_protocol_to_markdown(protocol, mission.title)

    # Compute content hash for dedup
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

    # Build metadata
    metadata = {
        "mission_id": mission.mission_id,
        "auto_generated": True,
        "quality_checkpoints": protocol.get("quality_checkpoints", []),
    }
    if mission.deepsearch_job_id:
        metadata["deepsearch_job_id"] = mission.deepsearch_job_id

    owner_id, workspace_id = project_owner_workspace(db, mission.project_id)

    # Create report
    report = Report(
        origin="mission",
        project_id=str(mission.project_id),
        owner_id=owner_id,
        workspace_id=workspace_id,
        title=f"Research: {mission.title}",
        report_type="markdown",
        prompt=auto_report_prompt(mission.mission_id),
        content=content,
        content_hash=content_hash,
        status="draft",
        tokens_used=0,  # Not from synthesis
        chunk_count=0,  # Will update after linking sources
        # No caller asked for this row: the server writes it when the mission finishes.
        **written_by(SERVER_WRITER),
    )
    db.add(report)
    db.flush()  # Get report.id

    logger.debug("Created report %s for mission %s", report.id, mission.mission_id)

    # Link sources from auto-ingested document chunks
    chunk_count = 0
    if mission.result_document_ids:
        for doc_id_str in mission.result_document_ids:
            try:
                doc_id = UUID(doc_id_str)
                chunks = get_document_chunks(db, doc_id, limit=10)
                for chunk in chunks:
                    source = ReportSource(
                        report_id=report.id,
                        source_type="chunk",
                        source_id=str(chunk.id),
                    )
                    db.add(source)
                    chunk_count += 1
                logger.debug(
                    "Linked %d chunks from document %s to report %s",
                    len(chunks),
                    doc_id,
                    report.id,
                )
            except (ValueError, TypeError) as exc:
                logger.warning(
                    "Invalid document ID %s in mission %s: %s",
                    doc_id_str,
                    mission.mission_id,
                    exc,
                )

    # Update chunk count
    report.chunk_count = chunk_count

    # Update mission with report reference
    mission.result_report_id = report.id
    db.commit()
    db.refresh(report)

    logger.info(
        "Successfully created report %s for mission %s with %d source chunks",
        report.id,
        mission.mission_id,
        chunk_count,
    )

    return report


def repair_report_from_protocol(
    db: Session,
    mission: Mission,
    protocol: dict[str, Any],
) -> Report:
    """Repair a legacy auto-generated draft report in place.

    The matching project plus exact legacy prompt/content signature form the
    provenance fence. User-created, finalized, and already-versioned reports
    are never overwritten by this path.
    """
    if not protocol:
        raise AutoReportError(
            "No protocol data to repair report from",
            category="empty_protocol",
        )
    if mission.result_report_id is None:
        raise AutoReportError(
            f"Mission {mission.mission_id} has no linked report",
            category="unexpected_report_error",
        )

    report = db.get(Report, mission.result_report_id)
    if report is None or not is_legacy_auto_generated_draft(report, mission):
        raise AutoReportError(
            f"Mission {mission.mission_id} has no eligible legacy auto-report",
            category="unexpected_report_error",
        )

    content = format_protocol_to_markdown(protocol, mission.title)
    report.content = content
    report.content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    report.prompt = auto_report_prompt(mission.mission_id)
    db.commit()
    db.refresh(report)

    logger.info(
        "Repaired auto-report %s in place for mission %s",
        report.id,
        mission.mission_id,
    )
    return report


class AutoReportService:
    """Service for automatically creating reports from mission protocols."""

    def create_report_from_protocol(
        self,
        db: Session,
        mission: Mission,
        protocol: dict[str, Any],
    ) -> Report:
        """Create a Report from result_protocol.

        Wraps the module-level function for dependency injection.
        """
        return create_report_from_protocol(db, mission, protocol)

    def repair_report_from_protocol(
        self,
        db: Session,
        mission: Mission,
        protocol: dict[str, Any],
    ) -> Report:
        """Repair an eligible linked auto-report without creating artifacts."""
        return repair_report_from_protocol(db, mission, protocol)


# Module-level singleton
_service: AutoReportService | None = None


def get_auto_report_service() -> AutoReportService:
    """Get or create the auto-report service instance."""
    global _service
    if _service is None:
        _service = AutoReportService()
    return _service
