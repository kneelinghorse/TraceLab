"""Counting the calls agents make (S69-READS).

One small row is written for each call by a signed-in caller that was made with an API
key, or that named itself as the MCP package. The web app's own page loads get none; they
stay in the request logs. So does every call with nobody signed in, whatever it calls
itself: anyone can send the package's name, and a count that a stranger can write to is a
way to fill the table and to put words in front of whoever reads the review.

A row says what kind of call it was, who made it, whether it succeeded and how many
results it returned. Nothing sees the caller, the outcome and the result count in one
place, so the row is put together by one middleware from what each step left behind:
signing in leaves the caller, a route leaves the project, the mission, its result count
and the length of what was searched for, and the middleware adds the response's status.

Counting never costs the caller anything. The row is written after the answer has gone
out, on threads kept for the purpose, and a row that cannot be written is logged as an
error.

These rows are a count. Nothing reads them to decide what a caller may do.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.datastructures import Headers, QueryParams
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.attribution import KEY, SIGNED_IN, client_string, stored_header
from app.core.config import settings
from app.core.database import SessionLocal

if TYPE_CHECKING:
    from app.core.security import AuthenticatedUser

# A child of uvicorn's logger, as the reconciler's is, so that what it says is printed.
logger = logging.getLogger("uvicorn.error.access_events")

# Rows are removed once they are this old.
KEEP_DAYS = 180

# How the MCP package names itself, from 2.2.2 on: "tracelab-mcp/<version> (<platform>) ...".
PACKAGE_CLIENT = "tracelab-mcp/"

# One id per tool call, sent by the package on every request the tool call makes.
TOOL_CALL_HEADER = "x-tracelab-tool-call"
TOOL_CALL_MAX_LENGTH = 64

# A call that sends this header with the value "benchmark" is stored with that label.
PURPOSE_HEADER = "x-tracelab-purpose"
BENCHMARK = "benchmark"

# Rows are written on this many threads of their own, so that a slow database cannot use up
# the threads the rest of the app shares. That also bounds the connections counting holds.
WRITERS = 2

# With this many rows waiting to be written the database is not keeping up. Further rows are
# left out, and the log says so, until there is room again.
MAX_WAITING = 200

OTHER = "other"

# The kind of a call is the kind of the route function that answered it. A function is
# named as the row's handler is: its module under app.api.v1, then its name.
KIND_OF_HANDLER: dict[str, str] = {
    "missions.get_mission_status": "mission_status",
    "evidence.capture_evidence": "evidence_capture",
    "evidence.upsert_note": "session_note",
    "missions.create_mission": "mission_create",
    "missions.create_and_submit_mission": "mission_create_submit",
    "missions.submit_mission": "mission_submit",
    "documents.upload_document": "document_upload",
    "app.onboarding.api.register_document": "document_upload",
    "evidence.promote_evidence": "session_promote",
    "documents.list_document_chunks": "document_chunks",
    "documents.get_document_content": "document_content",
    "documents.get_document": "document",
    "reports.get_report": "report",
    "evidence.list_evidence": "ledger_list",
    "evidence.search_evidence": "ledger_search",
    "evidence.get_evidence_entry": "ledger_entry",
    "retrieval.search_chunks": "document_search",
    "search.run_rag_search": "document_search",
    "pedr_search.pedr_search": "document_search",
    "search.ask_question": "ask",
    "pedr_preflight.preflight_query": "preflight",
    "graph_neighborhood.get_neighborhood": "relationship_graph",
    "graph_neighborhood.graph_stats": "relationship_graph",
    "relationships.get_relationship_context": "relationship_graph",
    "pedr_related.get_related_entities": "relationship_graph",
}

# Every route function of these modules has the one kind.
KIND_OF_MODULE: dict[str, str] = {
    "librarian": "librarian",
    "saved_searches": "saved_search",
}

KINDS: tuple[str, ...] = (
    "mission_status",
    "evidence_capture",
    "session_note",
    "mission_create",
    "mission_create_submit",
    "mission_submit",
    "document_upload",
    "session_promote",
    "document_chunks",
    "document_content",
    "document",
    "report",
    "ledger_list",
    "ledger_search",
    "ledger_entry",
    "document_search",
    "ask",
    "preflight",
    "saved_search",
    "relationship_graph",
    "librarian",
    OTHER,
)

_ROUTES_PACKAGE = "app.api.v1."
_HANDLER_MAX_LENGTH = 100


def handler_name(endpoint: Any) -> str | None:
    """The name a route function is stored and looked up by, or nothing when there is none."""
    module = getattr(endpoint, "__module__", None)
    name = getattr(endpoint, "__name__", None)
    if not module or not name:
        return None
    return f"{module.removeprefix(_ROUTES_PACKAGE)}.{name}"[:_HANDLER_MAX_LENGTH]


def kind_of(endpoint: Any) -> str:
    """The kind a call answered by this route function is counted under."""
    handler = handler_name(endpoint)
    if handler is None:
        return OTHER
    kind = KIND_OF_HANDLER.get(handler)
    if kind is not None:
        return kind
    return KIND_OF_MODULE.get(handler.rpartition(".")[0], OTHER)


def is_counted(caller: AuthenticatedUser | None, client: str | None) -> bool:
    """Whether a call gets a row: someone is signed in, with a key or under the package's name."""
    if caller is None:
        return False
    if caller.api_key_id is not None:
        return True
    return client is not None and client.startswith(PACKAGE_CLIENT)


# --------------------------------------------------------------------------- what each step leaves


@dataclass
class _Notes:
    """What the steps of one request left for its row."""

    caller: AuthenticatedUser | None = None
    project_id: UUID | None = None
    mission_id: UUID | None = None
    results: int | None = None
    page: int | None = None
    query: str | None = None


_notes: ContextVar[_Notes | None] = ContextVar("access_event_notes", default=None)


def note_caller(user: AuthenticatedUser | None) -> None:
    """Signing in leaves the caller here. Outside a request this does nothing."""
    notes = _notes.get()
    if notes is not None and user is not None:
        notes.caller = user


def note(
    *,
    project_id: UUID | None = None,
    mission_id: UUID | None = None,
    results: int | None = None,
    page: int | None = None,
    query: str | None = None,
) -> None:
    """A route leaves what it knows about the call here. Outside a request this does nothing.

    Only what is given is kept, so a route may call this more than once.
    """
    notes = _notes.get()
    if notes is None:
        return
    if project_id is not None:
        notes.project_id = project_id
    if mission_id is not None:
        notes.mission_id = mission_id
    if results is not None:
        notes.results = results
    if page is not None:
        notes.page = page
    if query is not None:
        notes.query = query


# --------------------------------------------------------------------------- the row


def _as_uuid(value: Any) -> UUID | None:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        return None


def _named_in_the_address(scope: Scope, name: str) -> UUID | None:
    """An id the request's path or query string carries under this name, if it is one."""
    in_path = (scope.get("path_params") or {}).get(name)
    if in_path is not None:
        return _as_uuid(in_path)
    query_string = scope.get("query_string") or b""
    if name.encode() not in query_string:
        return None
    return _as_uuid(QueryParams(query_string).get(name))


def _row_for(
    scope: Scope, notes: _Notes, status_code: int, arrived_at: datetime, duration_ms: int,
) -> dict[str, Any] | None:
    """The row for a finished call, or nothing when the call is not one that is counted."""
    headers = Headers(scope=scope)
    client = client_string(headers.get("user-agent"))
    caller = notes.caller
    if caller is None or not is_counted(caller, client):
        return None

    endpoint = scope.get("endpoint")
    purpose = (headers.get(PURPOSE_HEADER) or "").strip().lower()
    query = notes.query.strip() if notes.query is not None else None
    return {
        "occurred_at": arrived_at,
        "kind": kind_of(endpoint),
        "handler": handler_name(endpoint),
        "method": str(scope.get("method", ""))[:8],
        "status_code": status_code,
        "duration_ms": duration_ms,
        "signed_in_by": KEY if caller.api_key_id is not None else SIGNED_IN,
        "key_id": caller.api_key_id,
        "user_id": caller.user_id,
        "role": caller.role,
        "client": client,
        "tool_call": stored_header(headers.get(TOOL_CALL_HEADER), TOOL_CALL_MAX_LENGTH),
        "project_id": notes.project_id or _named_in_the_address(scope, "project_id"),
        "mission_id": notes.mission_id or _named_in_the_address(scope, "mission_id"),
        "result_count": notes.results,
        "page": notes.page,
        "purpose": BENCHMARK if purpose == BENCHMARK else None,
        "query_length": len(query) if query is not None else None,
        "query_text": query if query is not None and settings.access_events_store_query else None,
    }


def _reason(error: Exception) -> str:
    """Why a row was not written, in one line that holds none of the row's values."""
    cause = getattr(error, "orig", None) or error
    first_line = (str(cause).strip().splitlines() or [""])[0]
    return f"{type(cause).__name__}: {first_line[:300]}"


def _write(values: dict[str, Any]) -> None:
    from app.models.access_event import AccessEvent

    db = SessionLocal()
    try:
        db.add(AccessEvent(**values))
        db.commit()
    finally:
        db.close()


class _OncePerMinute:
    """Says yes at most once a minute, so that a standing fault does not fill the log."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._last: float | None = None

    def __call__(self) -> bool:
        now = self._clock()
        if self._last is not None and now - self._last < 60:
            return False
        self._last = now
        return True


_writers = ThreadPoolExecutor(max_workers=WRITERS, thread_name_prefix="access-events")
_room = threading.BoundedSemaphore(MAX_WAITING)
_behind = _OncePerMinute()


def _write_and_make_room(values: dict[str, Any], room: threading.BoundedSemaphore) -> None:
    """Write one row, then give back its place among those waiting, whatever became of it."""
    try:
        _write(values)
    finally:
        room.release()


# The rows of calls that failed with an error of the server's, still being written.
_later: set[asyncio.Task[None]] = set()


async def _count(scope: Scope, notes: _Notes, status_code: int, arrived_at: datetime, duration_ms: int) -> None:
    """Write the row for a finished call, if it is one that is counted. Never raises."""
    try:
        values = _row_for(scope, notes, status_code, arrived_at, duration_ms)
        if values is None:
            return
        room = _room
        if not room.acquire(blocking=False):
            if _behind():
                logger.error(
                    "access events are not being counted: %s rows are waiting to be written", MAX_WAITING,
                )
            return
        try:
            written = asyncio.get_running_loop().run_in_executor(_writers, _write_and_make_room, values, room)
        except BaseException:
            room.release()
            raise
        await written
    except Exception as error:
        # A database error's own text repeats the statement and the row's values, and
        # with storing switched on those include what was searched for. So only the
        # database's first line is logged for one, and the traceback for anything else.
        from_the_database = isinstance(error, SQLAlchemyError)
        logger.error(
            "access event not counted: %s %s answered %s: %s",
            scope.get("method"),
            handler_name(scope.get("endpoint")) or "no route",
            status_code,
            _reason(error),
            exc_info=not from_the_database,
        )


def _count_later(scope: Scope, notes: _Notes, status_code: int, arrived_at: datetime, duration_ms: int) -> None:
    """Write the row without being waited for."""
    task = asyncio.get_running_loop().create_task(_count(scope, notes, status_code, arrived_at, duration_ms))
    _later.add(task)
    task.add_done_callback(_later.discard)


class AccessEventsMiddleware:
    """Writes the row for a counted call once its answer has gone out."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        arrived_at, started = datetime.utcnow(), time.monotonic()
        notes = _Notes()
        token = _notes.set(notes)
        status_code: int | None = None
        answered: float | None = None

        async def send_and_see(message: Message) -> None:
            nonlocal status_code, answered
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                answered = time.monotonic()

        def took() -> int:
            """From arrival to the end of the answer, not of any work the route did after it."""
            return int(((answered if answered is not None else time.monotonic()) - started) * 1000)

        try:
            await self.app(scope, receive, send_and_see)
        except Exception:
            # The server answers 500 only once this has been raised again, so the row is
            # written afterwards and is not waited for.
            _count_later(scope, notes, status_code or 500, arrived_at, took())
            raise
        else:
            await _count(scope, notes, status_code or 500, arrived_at, took())
        finally:
            _notes.reset(token)


# --------------------------------------------------------------------------- kept 180 days


def prune(db: Session, *, now: datetime | None = None) -> int:
    """Remove the rows older than the period they are kept for. Returns how many went."""
    from app.models.access_event import AccessEvent

    oldest_kept = (now or datetime.utcnow()) - timedelta(days=KEEP_DAYS)
    removed = (
        db.query(AccessEvent).filter(AccessEvent.occurred_at < oldest_kept).delete(synchronize_session=False)
    )
    db.commit()
    return int(removed or 0)
