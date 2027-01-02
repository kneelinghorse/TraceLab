"""How a row came to be written.

A new mission, ledger entry, report or document records whether it was written with a
key, with a signed-in token, or by the server itself, and the client the request named
itself as. A row written with a key also keeps the key's id and a copy of its name:
keys are deleted outright when they are revoked, so the row holds no foreign key and
the copy is all that remains of the key.

These values say who wrote a row. Nothing reads them to decide what a caller may do.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import UUID

if TYPE_CHECKING:
    from app.core.security import AuthenticatedUser

# The three values of writer_kind.
KEY = "key"
SIGNED_IN = "token"  # a signed-in token: the web app, or a package set up with one
SERVER = "server"

# The width of every column that holds a client string.
CLIENT_MAX_LENGTH = 200


@dataclass(frozen=True)
class Writer:
    """Who wrote a row, as it is stored on the row."""

    kind: str
    key_id: UUID | None = None
    key_name: str | None = None
    client: str | None = None

    @classmethod
    def of(cls, user: AuthenticatedUser) -> Writer:
        """The writer of a row that a signed-in caller asked for."""
        if user.api_key_id is not None:
            return cls(KEY, key_id=user.api_key_id, key_name=user.api_key_name, client=user.client)
        return cls(SIGNED_IN, client=user.client)


# For rows no caller asked for: the result document and the report copy the server
# writes when a mission finishes.
SERVER_WRITER = Writer(SERVER)


def written_by(writer: Writer | None) -> dict[str, Any]:
    """The column values to build a new row with.

    ``None`` means the writer is not known, and leaves all four columns empty.
    """
    return {
        "writer_kind": writer.kind if writer else None,
        "writer_key_id": writer.key_id if writer else None,
        "writer_key_name": writer.key_name if writer else None,
        "writer_client": writer.client if writer else None,
    }


def stored_header(raw: str | None, max_length: int) -> str | None:
    """What a request header says, made safe to store: printable, trimmed and bounded."""
    if not raw:
        return None
    printable = "".join(character for character in raw if character.isprintable())
    return printable.strip()[:max_length].rstrip() or None


def client_string(raw: str | None) -> str | None:
    """What a request's User-Agent header says, made safe to store."""
    return stored_header(raw, CLIENT_MAX_LENGTH)
