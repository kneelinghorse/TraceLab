"""Report CRUD and synthesis endpoints."""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core import access_events
from app.core.attribution import Writer
from app.core.authorization import (
    accessible_filter,
    accessible_project_ids,
    authorize_or_403,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.security import AuthenticatedUser, require_authenticated_user
from app.models.collection import Collection
from app.models.project import Project
from app.schemas.report import (
    CitationSchema,
    DeleteResponse,
    ReportCreate,
    ReportDetailResponse,
    ReportListItem,
    ReportListResponse,
    ReportOrigin,
    ReportResponse,
    ReportSourceSchema,
    ReportUpdate,
)
from app.services.document_policy import document_read_policy
from app.services.ownership import default_workspace_id
from app.services.report_citations import original_documents, readable_citations, readable_source_records
from app.services.report_presentation import report_labels, report_text
from app.services.report_service import ReportService, get_report_service

router = APIRouter()

ReportServiceFactory = Callable[[], ReportService]


def get_report_service_factory() -> ReportServiceFactory:
    """Return the report service constructor without initializing synthesis."""
    return get_report_service


def _build_report_response(report, citations: list) -> ReportResponse:
    """Build ReportResponse from model and citations."""
    return ReportResponse(
        id=report.id,
        title=report.title,
        origin=report.origin,
        content=report.content,
        citations=[CitationSchema(**c) for c in citations],
        citation_status="validated" if getattr(report, "citation_manifest", None) is not None else "legacy_unavailable",
        generation_provenance=getattr(report, "generation_provenance", None),
        tokens_used=report.tokens_used,
        status=report.status,
        created_at=report.created_at,
    )


def _build_report_detail(report, db: Session, user: AuthenticatedUser) -> ReportDetailResponse:
    """Build detailed report response with sources."""
    sources = [ReportSourceSchema(**s) for s in readable_source_records(db, user, report)]
    return ReportDetailResponse(
        **report_labels(db, user, [report])[report.id],
        id=report.id,
        title=report.title,
        content=report_text(db, user, report),
        citations=[CitationSchema(**c) for c in readable_citations(db, user, report)],
        citation_status="validated" if getattr(report, "citation_manifest", None) is not None else "legacy_unavailable",
        generation_provenance=getattr(report, "generation_provenance", None),
        original_documents=original_documents(db, user, report),
        tokens_used=report.tokens_used,
        status=report.status,
        created_at=report.created_at,
        project_id=report.project_id,
        report_type=report.report_type,
        prompt=report.prompt,
        chunk_count=report.chunk_count,
        sources=sources,
        updated_at=report.updated_at,
    )


def _build_list_item(report, label: dict) -> ReportListItem:
    """Build list item from report model."""
    return ReportListItem(
        **label,
        id=report.id,
        title=report.title,
        status=report.status,
        report_type=report.report_type,
        tokens_used=report.tokens_used,
        chunk_count=report.chunk_count,
        project_id=report.project_id,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


@router.post("", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def create_report(
    request: ReportCreate,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    service_factory: ReportServiceFactory = Depends(get_report_service_factory),
) -> ReportResponse:
    """Create a new report by synthesizing content from a collection or chunks.

    Either collection_id OR chunk_ids must be provided.

    owner_id (the caller) + workspace_id (default Space) are resolved HERE and passed
    as scalar UUIDs into the service's own session (T48.4 parity), mirroring POST
    /collections — without owner_id a project-less report is minted NULL-owner and
    invisible to its own creator once rbac_enabled is on (a report with NULL project_id
    has no Space-inheritance fallback, so owner_id is its only non-admin access path).
    """
    if not request.collection_id and not request.chunk_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either collection_id or chunk_ids must be provided.",
        )

    project_scope = accessible_project_ids(current_user, db)
    if project_scope is not None:
        if request.collection_id is not None:
            collection = db.get(Collection, request.collection_id)
            if collection is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Collection not found.",
                )
            authorize_or_403(current_user, "read", collection, db)

        if request.project_id is not None:
            project = db.get(Project, request.project_id)
            if project is None or project.deleted_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Project not found.",
                )
            authorize_or_403(current_user, "create", project, db)

    try:
        service = service_factory()
        create_kwargs = dict(
            title=request.title,
            collection_id=request.collection_id,
            chunk_ids=request.chunk_ids,
            project_id=request.project_id,
            prompt=request.prompt,
            output_format=request.format,
            owner_id=current_user.user_id,
            workspace_id=default_workspace_id(db),
            writer=Writer.of(current_user),
        )
        if project_scope is not None:
            create_kwargs["accessible_project_ids"] = project_scope
        document_scope = document_read_policy(current_user, db)
        if document_scope is not None:
            create_kwargs["document_filter"] = document_scope
            create_kwargs["source_user"] = current_user
        report, citations = service.create_report(**create_kwargs)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return _build_report_response(report, readable_citations(db, current_user, report))


@router.get("", response_model=ReportListResponse)
def list_reports(
    project_id: UUID | None = Query(default=None, description="Filter by project"),
    origin: list[ReportOrigin] | None = Query(default=None, description="Filter by one or more origins; omitted includes all"),
    report_status: str | None = Query(
        default=None,
        alias="status",
        description="Filter by status (draft, final)",
    ),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    service: ReportService = Depends(get_report_service),
) -> ReportListResponse:
    """List reports with optional filtering and pagination.

    With RBAC enabled, non-privileged callers see only reports they own or whose
    owning project is in a Space they belong to (T47.3).
    """
    from app.models.report import Report

    reports, total = service.list_reports(
        project_id=project_id,
        status=report_status,
        origins=origin,
        page=page,
        page_size=page_size,
        access_filter=accessible_filter(current_user, Report, db),
    )
    labels = report_labels(db, current_user, reports)
    items = [_build_list_item(r, labels[r.id]) for r in reports]
    return ReportListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{report_id}", response_model=ReportDetailResponse)
def get_report(
    report_id: UUID,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    service: ReportService = Depends(get_report_service),
    db: Session = Depends(get_db),
) -> ReportDetailResponse:
    """Get a single report with its sources."""
    report = service.get_report(report_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    authorize_or_403(current_user, "read", report, db)
    access_events.note(project_id=report.project_id)
    return _build_report_detail(report, db, current_user)


@router.get("/{report_id}/export")
def export_report(
    report_id: UUID,
    format: str = Query(default="md", description="Export format: md, json, or txt"),
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    service: ReportService = Depends(get_report_service),
    db: Session = Depends(get_db),
) -> Response:
    """Export a report as markdown, JSON, or plain text."""
    import json as json_lib

    if format not in ("md", "json", "txt"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Format must be one of: md, json, txt",
        )

    report = service.get_report(report_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    authorize_or_403(current_user, "read", report, db)

    safe_title = report.title.replace(" ", "-").replace("/", "-")[:80]

    if format == "json":
        detail = _build_report_detail(report, db, current_user)
        content = json_lib.dumps(detail.model_dump(mode="json"), indent=2)
        media_type = "application/json"
        filename = f"{safe_title}.json"
    elif format == "txt":
        content = f"{report.title}\n{'=' * len(report.title)}\n\n{report_text(db, current_user, report)}"
        media_type = "text/plain"
        filename = f"{safe_title}.txt"
    else:  # md
        content = f"# {report.title}\n\n{report_text(db, current_user, report)}"
        media_type = "text/markdown"
        filename = f"{safe_title}.md"

    if format in ("md", "txt") and getattr(report, "citation_manifest", None) is not None:
        content += "\n\nSource citations\n"
        for citation in readable_citations(db, current_user, report):
            content += f"\n[{citation['marker']}] " + (
                settings.frontend_url.rstrip("/") + citation["href"] if citation["available"] else "Source unavailable"
            )

    # ASCII fallback keeps headers valid; UTF-8 titles retain a standards-based name.
    fallback = "".join(char if 32 <= ord(char) < 127 and char not in '\\"' else "-" for char in filename)
    disposition = f'attachment; filename="{fallback}"'
    if fallback != filename:
        disposition += "; filename*=UTF-8''" + quote(filename, safe="")
    return Response(content=content, media_type=media_type, headers={"Content-Disposition": disposition})


@router.put("/{report_id}", response_model=ReportDetailResponse)
def update_report(
    report_id: UUID,
    request: ReportUpdate,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    service: ReportService = Depends(get_report_service),
    db: Session = Depends(get_db),
) -> ReportDetailResponse:
    """Update report title or status."""
    existing = service.get_report(report_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    authorize_or_403(current_user, "update", existing, db)

    updates = request.model_dump(exclude_unset=True)
    report = service.update_report(report_id, updates=updates)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    # Reload to get sources
    report = service.get_report(report_id)
    return _build_report_detail(report, db, current_user)


@router.delete("/{report_id}", response_model=DeleteResponse)
def delete_report(
    report_id: UUID,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    service: ReportService = Depends(get_report_service),
    db: Session = Depends(get_db),
) -> DeleteResponse:
    """Delete a report and its sources."""
    existing = service.get_report(report_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    authorize_or_403(current_user, "delete", existing, db)
    deleted = service.delete_report(report_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    return DeleteResponse(success=True)
