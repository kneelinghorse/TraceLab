"""Record how missions, ledger entries, reports and documents were written."""

import sqlalchemy as sa

from alembic import op
from app.core.migration_locks import lock_tables_together
from app.models.types import GUID

revision = "060_row_writers"
down_revision = "059_report_origin"
branch_labels = None
depends_on = None

WRITTEN_TABLES = ("missions", "ledger_entries", "reports", "documents")


def _writer_columns() -> list[sa.Column]:
    # All nullable: rows from before this migration have no record, and stay that way.
    # writer_key_id is deliberately not a foreign key. Keys are deleted outright when
    # they are revoked, and the row has to keep saying which key wrote it.
    return [
        sa.Column("writer_kind", sa.String(16), nullable=True),
        sa.Column("writer_key_id", GUID(), nullable=True),
        sa.Column("writer_key_name", sa.String(255), nullable=True),
        sa.Column("writer_client", sa.String(200), nullable=True),
    ]


def upgrade() -> None:
    # Adding a nullable column is quick once the table is free. All five tables are taken
    # in one step, so nothing is held, and no other query made to wait, until all are free.
    lock_tables_together(op.get_bind(), (*WRITTEN_TABLES, "api_keys"))
    for table in WRITTEN_TABLES:
        with op.batch_alter_table(table) as batch:
            for column in _writer_columns():
                batch.add_column(column)
    with op.batch_alter_table("api_keys") as batch:
        batch.add_column(sa.Column("last_client", sa.String(200), nullable=True))


def downgrade() -> None:
    lock_tables_together(op.get_bind(), (*WRITTEN_TABLES, "api_keys"))
    with op.batch_alter_table("api_keys") as batch:
        batch.drop_column("last_client")
    for table in reversed(WRITTEN_TABLES):
        with op.batch_alter_table(table) as batch:
            for column in reversed(_writer_columns()):
                batch.drop_column(column.name)
