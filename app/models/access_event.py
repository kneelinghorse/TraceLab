"""One row per call made by an agent (S69-READS).

A count only. Nothing reads these rows to decide access, to limit or to bill. They name a
key, a user, a project and a mission by id and hold no foreign key to any of them, so a
count stays after the key is revoked or the project is deleted.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Index, Integer, String, Text

from app.core.attribution import CLIENT_MAX_LENGTH
from app.core.database import Base
from app.models.types import GUID


class AccessEvent(Base):
    __tablename__ = "access_events"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    # When the call arrived, in UTC.
    occurred_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    # A fixed name for a group of routes; see app.core.access_events.KINDS.
    kind = Column(String(32), nullable=False)
    # The route function that answered, so calls counted as "other" can still be told apart.
    handler = Column(String(100), nullable=True)
    method = Column(String(8), nullable=False)
    status_code = Column(Integer, nullable=False)
    # From the call's arrival to the end of its answer.
    duration_ms = Column(Integer, nullable=True)
    # "key", "token", or empty when the call was refused before anyone was signed in.
    signed_in_by = Column(String(16), nullable=True)
    key_id = Column(GUID(), nullable=True)
    user_id = Column(GUID(), nullable=True)
    role = Column(String(16), nullable=True)
    client = Column(String(CLIENT_MAX_LENGTH), nullable=True)
    tool_call = Column(String(64), nullable=True)
    project_id = Column(GUID(), nullable=True)
    mission_id = Column(GUID(), nullable=True)
    result_count = Column(Integer, nullable=True)
    purpose = Column(String(32), nullable=True)
    query_length = Column(Integer, nullable=True)
    # Empty unless ACCESS_EVENTS_STORE_QUERY is on.
    query_text = Column(Text, nullable=True)

    __table_args__ = (Index("ix_access_events_occurred_at", "occurred_at"),)
