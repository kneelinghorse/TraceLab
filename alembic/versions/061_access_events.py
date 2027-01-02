"""One row per call made by an agent (S69-READS).

A count only. Nothing reads these rows to decide access, to limit or to bill. The
table names a key, a user, a project and a mission by id and holds no foreign key to
any of them: a count must stay when the key is revoked or the project is deleted, and
writing one must never wait on another table.

A new table, so nothing else is locked while it is made.

Revision ID: 061_access_events
Revises: 060_row_writers
"""

import sqlalchemy as sa

from alembic import op
from app.models.types import GUID

revision = "061_access_events"
down_revision = "060_row_writers"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "access_events",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("handler", sa.String(100), nullable=True),
        sa.Column("method", sa.String(8), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("signed_in_by", sa.String(16), nullable=False),
        sa.Column("key_id", GUID(), nullable=True),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("role", sa.String(50), nullable=False),
        sa.Column("client", sa.String(200), nullable=True),
        sa.Column("tool_call", sa.String(64), nullable=True),
        sa.Column("project_id", GUID(), nullable=True),
        sa.Column("mission_id", GUID(), nullable=True),
        sa.Column("result_count", sa.Integer(), nullable=True),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("purpose", sa.String(32), nullable=True),
        sa.Column("query_length", sa.Integer(), nullable=True),
        sa.Column("query_text", sa.Text(), nullable=True),
    )
    op.create_index("ix_access_events_occurred_at", "access_events", ["occurred_at"])


def downgrade():
    op.drop_index("ix_access_events_occurred_at", table_name="access_events")
    op.drop_table("access_events")
