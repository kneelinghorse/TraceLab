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

What a caller chose is stored only in a form that cannot carry a message: its name as the
product names it begins with, its page number no larger than the column holds, and what
it searched for, when that is stored at all, without the character the database refuses.

These rows are a count. Nothing reads them to decide what a caller may do.
"""

from __future__ import annotations

import asyncio
import logging
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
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

# No more rows than this wait to be written. Two writers clear a burst of this size in a few
# seconds, so it is reached only when calls keep arriving faster than rows can be written, or
# the database is not answering. Further rows are then left out, and the log says how many,
# until there is room again. Each waiting row holds its call's task and a small dict.
MAX_WAITING = 2000

# The largest whole number the table's integer columns hold.
INTEGER_MAX = 2_147_483_647

# A caller's name is stored as the product names it begins with, and no more than this many.
CLIENT_PARTS = 3
UNRECOGNISED = "unrecognised"
# A name of up to 40 characters and a version of up to 24, which is what the MCP package
# cuts an agent's name and version to before it sends them; a platform of up to 16.
_NAME = r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}"
_A_PRODUCT = re.compile(rf"{_NAME}/[A-Za-z0-9][A-Za-z0-9.+_-]{{0,23}}")
_A_NAME_ALONE = re.compile(_NAME)
_A_PLATFORM = re.compile(r"\([A-Za-z0-9][A-Za-z0-9._-]{0,15}\)")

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


def client_label(sent: str | None) -> str | None:
    """What is stored of the name a caller sent: the product names it begins with.

    The name is text the caller chose, and the review that names clients is read by an
    administrator's agent. So a row keeps only the parts that have the form of a product:
    "name/version", or first a name alone, or after the first a single word in brackets.
    It stops at the first part that has not, and keeps three at most. Nothing when no
    name was sent; "unrecognised" when one was and it did not begin with a product.
    """
    cleaned = client_string(sent)
    if cleaned is None:
        return None
    kept: list[str] = []
    for part in cleaned.split()[:CLIENT_PARTS]:
        is_a_product = _A_PRODUCT.fullmatch(part) is not None
        fits_its_place = _A_PLATFORM.fullmatch(part) if kept else _A_NAME_ALONE.fullmatch(part)
        if not is_a_product and fits_its_place is None:
            break
        kept.append(part)
    return " ".join(kept) if kept else UNRECOGNISED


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
    sent_as = headers.get("user-agent")
    caller = notes.caller
    if caller is None or not is_counted(caller, client_string(sent_as)):
        return None

    endpoint = scope.get("endpoint")
    purpose = (headers.get(PURPOSE_HEADER) or "").strip().lower()
    # PostgreSQL holds no NUL in text, and a row it refuses is a call not counted.
    query = notes.query.replace("\x00", "").strip() if notes.query is not None else None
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
        "client": client_label(sent_as),
        "tool_call": stored_header(headers.get(TOOL_CALL_HEADER), TOOL_CALL_MAX_LENGTH),
        "project_id": notes.project_id or _named_in_the_address(scope, "project_id"),
        "mission_id": notes.mission_id or _named_in_the_address(scope, "mission_id"),
        "result_count": notes.results,
        "page": min(notes.page, INTEGER_MAX) if notes.page is not None else None,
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


class _LeftOut:
    """Counts the rows left out for want of room, and has it said at most once a minute."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._last: float | None = None
        self._lock = threading.Lock()
        # Rows left out since the log was last told.
        self.left_out = 0

    def one_more(self) -> int | None:
        """Count one row. Returns how many to report now, or nothing within the minute."""
        with self._lock:
            self.left_out += 1
            now = self._clock()
            if self._last is not None and now - self._last < 60:
                return None
            self._last = now
            to_report, self.left_out = self.left_out, 0
            return to_report


_writers = ThreadPoolExecutor(max_workers=WRITERS, thread_name_prefix="access-events")
_room = threading.BoundedSemaphore(MAX_WAITING)
_behind = _LeftOut()

# The call a row is for, as the log names it: its method, its route function, its status.
_Call = tuple[Any, str, int]


def _not_counted(call: _Call, error: Exception) -> None:
    # A database error's own text repeats the statement and the row's values, and
    # with storing switched on those include what was searched for. So only the
    # database's first line is logged for one, and the traceback for anything else.
    from_the_database = isinstance(error, SQLAlchemyError)
    logger.error(
        "access event not counted: %s %s answered %s: %s",
        *call,
        _reason(error),
        exc_info=False if from_the_database else error,
    )


def _write_and_say(values: dict[str, Any], call: _Call) -> None:
    """Write one row, on a writer's thread.

    A row that cannot be written is logged here, where it happens: by then the call may
    have been cancelled, and nobody is waiting to hear of it.
    """
    try:
        _write(values)
    except Exception as error:
        _not_counted(call, error)


def _hand_over(values: dict[str, Any], call: _Call) -> Future[None] | None:
    """Give a row to the writers. Nothing comes back when there is no room for it."""
    room = _room
    if not room.acquire(blocking=False):
        left_out = _behind.one_more()
        if left_out is not None:
            logger.error(
                "access events not counted: %s left out since this was last said, "
                "because %s rows were already waiting to be written",
                left_out,
                MAX_WAITING,
            )
        return None
    try:
        written = _writers.submit(_write_and_say, values, call)
    except BaseException:
        room.release()
        raise
    # The place is given back when the row has been written, has failed, or was cancelled
    # before a writer reached it. A writer never runs a cancelled row, so it cannot be left
    # to the writer.
    written.add_done_callback(lambda _done: room.release())
    return written


# The rows of calls that failed with an error of the server's, still being written.
_later: set[asyncio.Task[None]] = set()


async def _count(scope: Scope, notes: _Notes, status_code: int, arrived_at: datetime, duration_ms: int) -> None:
    """Write the row for a finished call, if it is one that is counted.

    Raises nothing of its own. Only a cancellation of the call passes through.
    """
    call: _Call = (scope.get("method"), handler_name(scope.get("endpoint")) or "no route", status_code)
    try:
        values = _row_for(scope, notes, status_code, arrived_at, duration_ms)
        written = _hand_over(values, call) if values is not None else None
    except Exception as error:
        _not_counted(call, error)
        return
    if written is None:
        return
    try:
        await asyncio.wrap_future(written, loop=asyncio.get_running_loop())
    except asyncio.CancelledError:
        # The call was cancelled, which happens when the server is stopping. A row a writer
        # has begun is still written. One still waiting is not, and the log says so.
        if written.cancel():
            logger.error(
                "access event not counted: %s %s answered %s: "
                "the call was cancelled while its row waited to be written",
                *call,
            )
        raise
    except Exception as error:
        # The writer says itself when a row cannot be written. This is a fault in the writer.
        _not_counted(call, error)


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
