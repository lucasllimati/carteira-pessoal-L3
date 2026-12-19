"""note launch

Revision ID: 0055
Revises: 0054
Create Date: 2026-12-19 18:00:00

Brokerage notes can now create the trade of a line that has none (ADR 0028):
`brokerage_note_fees.is_created` marks those, so undoing the note deletes them. New
`note_titles` table remembers, per person, the ticker chosen for a note title ("TAURUS
ARMAS PN N2" -> TASA4) to fill and match the next notes. Company names only, no personal
data. Existing rows get `is_created = false`; the downgrade drops both.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0055"
down_revision: str | None = "0054"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "brokerage_note_fees",
        sa.Column("is_created", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_table(
        "note_titles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_note_titles__user_id__users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "title", name=op.f("pk_note_titles")),
    )


def downgrade() -> None:
    op.drop_table("note_titles")
    op.drop_column("brokerage_note_fees", "is_created")
