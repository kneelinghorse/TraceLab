"""The Librarian's HTTP surface (LIB-1).

Human-principal conversations, mission drafts, reviewed project descriptions
and read-only duplicate comparisons, authorized with the caller's own principal.
A turn in answer mode answers a question from the project's documents instead.
"""

from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi import status as http_status
from sqlalchemy.orm import Session

from app.api.v1.missions import _to_response
from app.core.attribution import Writer
from app.core.authorization import authorize_or_403, is_service_principal
from app.core.database import get_db
from app.core.security import AuthenticatedUser, require_authenticated_user
from app.models.project import Project
from app.schemas.librarian import (
    ChunkRef,
    CreatedMissionResponse,
    CreateFromDraftRequest,
    DraftRequest,
    DraftResponse,
    EvidenceRef,
    TurnRequest,
    TurnResponse,
)
from app.schemas.librarian_collections import CollectionAcceptRequest, CollectionDraftRequest
from app.schemas.librarian_description import (
    DescriptionAcceptRequest,
    DescriptionDraftRequest,
    DescriptionRestoreRequest,
)
from app.schemas.librarian_duplicates import DuplicateCompareRequest, DuplicateScanRequest
from app.schemas.librarian_reports import ReportAcceptRequest, ReportDraftRequest
from app.services.collection import CollectionService, get_collection_service
from app.services.librarian import (
    LibrarianConflict,
    LibrarianDraftError,
    LibrarianService,
)
from app.services.librarian_collections import accept_collection, collection_provenance, draft_collections
from app.services.librarian_description import (
    accept_description,
    description_state,
    draft_description,
    restore_description,
)
from app.services.librarian_duplicates import compare_duplicates, scan_duplicates
from app.services.librarian_model import (
    APIError,
    LibrarianUnavailable,
    RateLimitError,
    get_librarian_model,
)
from app.services.librarian_reports import accept_report, draft_report, report_sources
from app.services.mission_service import MissionValidationError

logger = logging.getLogger(__name__)

router = APIRouter()


def get_librarian_service() -> LibrarianService:
    """Dependency factory; tests override it with a service built on a fake model."""
    return LibrarianService(model_factory=get_librarian_model)


def _load_project(
    db: Session,
    current_user: AuthenticatedUser,
    project_id: UUID,
    action: str,
) -> Project:
    project = db.query(Project).filter(Project.id == project_id, Project.deleted_at.is_(None)).first()
    if project is None:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Project not found.")
    authorize_or_403(current_user, action, project, db)
    return project


def _require_human(current_user: AuthenticatedUser) -> None:
    # The Librarian acts as its user, never as a service role (roadmap principle 4).
    if is_service_principal(current_user):
        raise HTTPException(
            status_code=http_status.HTTP_403_FORBIDDEN,
            detail="The Librarian requires a human user principal.",
        )


def _provider_error(exc: Exception) -> HTTPException:
    logger.error("Librarian model provider error: %s", exc)
    return HTTPException(
        status_code=http_status.HTTP_502_BAD_GATEWAY,
        detail="The Librarian's model provider returned an error. Try again shortly.",
    )


@router.post("/turns", response_model=TurnResponse)
def librarian_turn(
    payload: TurnRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    service: LibrarianService = Depends(get_librarian_service),
) -> TurnResponse:
    """One turn. Corpus claims are validated against evidence or chunks retrieved in this turn."""
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "read") if payload.project_id else None
    try:
        # The schema guarantees a project in answer mode.
        if project is not None and payload.mode == "answer":
            result = service.answer(db, current_user, project, payload.messages[-1].content, payload.max_tokens)
        else:
            result = service.converse(db, current_user, project, payload.messages)
    except LibrarianUnavailable as exc:
        raise HTTPException(status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except (RateLimitError, APIError) as exc:
        raise _provider_error(exc) from exc
    return TurnResponse(
        segments=result.reply.segments,
        suggested_action=result.reply.suggested_action,
        evidence=[
            EvidenceRef(
                id=entry.id,
                claim=entry.claim,
                source_url=entry.source_url,
                disposition=entry.disposition,
                href=f"/evidence/{entry.id}",
            )
            for entry in result.evidence
        ],
        chunks=[
            ChunkRef(
                id=chunk.chunk_id,
                document_id=chunk.document_id,
                document_name=chunk.document_name,
                chunk_index=chunk.chunk_index,
                snippet=chunk.snippet,
                href=chunk.href,
            )
            for chunk in result.chunks
        ],
        no_evidence=result.no_evidence,
        withheld_count=result.withheld_count,
        usage=result.usage,
        model=result.model,
    )


@router.post("/drafts", response_model=DraftResponse)
def librarian_draft(
    payload: DraftRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    service: LibrarianService = Depends(get_librarian_service),
) -> DraftResponse:
    """Turn the conversation into a mission draft, compiled and linted but not saved."""
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "read")
    try:
        result = service.draft_mission(project, payload.messages, db=db, user=current_user)
    except LibrarianUnavailable as exc:
        raise HTTPException(status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except LibrarianDraftError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"The Librarian could not produce a valid mission draft: {exc}",
        ) from exc
    except (RateLimitError, APIError) as exc:
        raise _provider_error(exc) from exc
    return DraftResponse(
        draft=result.draft,
        preview=result.preview,
        preview_error=result.preview_error,
        lint_errors=result.lint_errors,
        lint_warnings=result.lint_warnings,
        notes=result.notes,
        usage=result.usage,
        model=result.model,
    )


@router.post(
    "/missions",
    response_model=CreatedMissionResponse,
    status_code=http_status.HTTP_201_CREATED,
    responses={200: {"description": "The same draft was already created; the existing mission is returned."}},
)
def librarian_create_mission(
    payload: CreateFromDraftRequest,
    response: Response,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    service: LibrarianService = Depends(get_librarian_service),
) -> CreatedMissionResponse:
    """Create the reviewed draft as a pristine draft mission. Explicit, human-confirmed, idempotent."""
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "create")
    try:
        mission, created = service.create_mission(db, project, payload.draft, writer=Writer.of(current_user))
    except LibrarianConflict as exc:
        raise HTTPException(status_code=http_status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except MissionValidationError as exc:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not created:
        response.status_code = http_status.HTTP_200_OK
    return CreatedMissionResponse(mission=_to_response(mission), created=created)


@router.get("/descriptions/{project_id}")
def librarian_description_state(
    project_id: UUID,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, project_id, "read")
    return description_state(db, current_user, project)


@router.post("/descriptions/draft")
def librarian_description_draft(
    payload: DescriptionDraftRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    service: LibrarianService = Depends(get_librarian_service),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "update")
    try:
        return draft_description(db, current_user, project, payload.prompt, service)
    except LibrarianConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except LibrarianDraftError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except LibrarianUnavailable as exc:
        raise HTTPException(503, detail=str(exc)) from exc
    except (RateLimitError, APIError) as exc:
        raise _provider_error(exc) from exc


@router.post("/descriptions/accept")
def librarian_description_accept(
    payload: DescriptionAcceptRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "update")
    try:
        return accept_description(db, current_user, project, payload.proposal_token, payload.description)
    except LibrarianConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except LibrarianDraftError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.post("/descriptions/restore")
def librarian_description_restore(
    payload: DescriptionRestoreRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "update")
    try:
        return restore_description(db, current_user, project, payload.proposal_id)
    except LibrarianConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@router.post("/duplicates/scan")
def librarian_duplicate_scan(
    payload: DuplicateScanRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "read")
    return scan_duplicates(db, current_user, project)


@router.post("/duplicates/compare")
def librarian_duplicate_compare(
    payload: DuplicateCompareRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "read")
    try:
        return compare_duplicates(db, current_user, project, payload.document_ids, payload.candidate_id)
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    except LibrarianConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@router.post("/collections/draft")
def librarian_collection_draft(
    payload: CollectionDraftRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    service: LibrarianService = Depends(get_librarian_service),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "read")
    try:
        return draft_collections(db, current_user, project, payload.prompt, service)
    except LibrarianConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except LibrarianDraftError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except LibrarianUnavailable as exc:
        raise HTTPException(503, detail=str(exc)) from exc
    except (RateLimitError, APIError) as exc:
        raise _provider_error(exc) from exc


@router.post("/collections/accept")
def librarian_collection_accept(
    payload: CollectionAcceptRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    service: CollectionService = Depends(get_collection_service),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "read")
    try:
        return accept_collection(db, current_user, project, payload, service)
    except LibrarianConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except LibrarianDraftError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.get("/collections/{collection_id}")
def librarian_collection_provenance(
    collection_id: UUID,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_human(current_user)
    try:
        return collection_provenance(db, current_user, collection_id)
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.get("/reports/sources")
def librarian_report_sources(
    project_id: UUID,
    collection_id: UUID | None = None,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, project_id, "read")
    try:
        return report_sources(db, current_user, project, collection_id)
    except LibrarianConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@router.post("/reports/draft")
def librarian_report_draft(
    payload: ReportDraftRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    service: LibrarianService = Depends(get_librarian_service),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "read")
    try:
        return draft_report(db, current_user, project, payload, service)
    except LibrarianConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except LibrarianDraftError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except LibrarianUnavailable as exc:
        raise HTTPException(503, detail=str(exc)) from exc
    except (RateLimitError, APIError) as exc:
        raise _provider_error(exc) from exc


@router.post("/reports/accept")
def librarian_report_accept(
    payload: ReportAcceptRequest,
    current_user: AuthenticatedUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_human(current_user)
    project = _load_project(db, current_user, payload.project_id, "create")
    try:
        return accept_report(db, current_user, project, payload, writer=Writer.of(current_user))
    except LibrarianConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except LibrarianDraftError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
