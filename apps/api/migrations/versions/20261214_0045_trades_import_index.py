"""index trades.import_id

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-14 15:00:00

`trades.import_id` was the only import FK without an index (data-engineer review
DE-7): undoing an import (`ON DELETE SET NULL` and the delete of its rows) scanned the
table. `trades` is small (one person's ledger, with a ceiling), so a plain
`CREATE INDEX` is enough. The downgrade drops the index.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(op.f("ix_trades__import_id"), "trades", ["import_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_trades__import_id"), table_name="trades")
