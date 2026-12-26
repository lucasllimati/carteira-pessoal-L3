"""purchase reasons with a reread reminder, and warranties with the receipt

Revision ID: 0085
Revises: 0084
Create Date: 2026-12-26 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0085"
down_revision: str | None = "0084"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    now = sa.text("now()")
    op.create_table(
        "purchase_reasons",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("ticker", sa.String(12), nullable=False),
        sa.Column("bought_on", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("reread_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_reasons")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_purchase_reasons__user_id__users"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(op.f("ix_purchase_reasons__user_id"), "purchase_reasons", ["user_id"])
    op.create_table(
        "finance_warranties",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.LargeBinary(), nullable=False),
        sa.Column("bought_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(4), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.CheckConstraint("ends_on >= bought_on", name=op.f("ck_finance_warranties__dates_order")),
        sa.CheckConstraint(
            "(kind IS NULL AND size_bytes IS NULL AND content IS NULL)"
            " OR (kind IS NOT NULL AND kind IN ('pdf', 'png', 'jpeg', 'webp')"
            " AND size_bytes IS NOT NULL AND size_bytes BETWEEN 1 AND 2097152"
            " AND content IS NOT NULL)",
            name=op.f("ck_finance_warranties__file_complete"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_warranties")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_warranties__user_id__users"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(op.f("ix_finance_warranties__user_id"), "finance_warranties", ["user_id"])


def downgrade() -> None:
    op.drop_table("finance_warranties")
    op.drop_table("purchase_reasons")
