"""darf payments: the DARF paid by the person (date and the amounts on the paid slip)

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-22 21:00:00

Income tax stays derived from the ledger on every request (ADR 0007); only the fact that
the person paid a month's DARF is stored, like the opening losses. Per person (the DARF
belongs to the taxpayer), not per portfolio. Fine and interest are the ones on the paid
slip, never computed here.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "darf_payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("principal", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("fine", sa.Numeric(precision=20, scale=2), server_default="0", nullable=False),
        sa.Column(
            "interest", sa.Numeric(precision=20, scale=2), server_default="0", nullable=False
        ),
        sa.Column("currency", sa.String(length=3), server_default="BRL", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM period) = 1", name=op.f("ck_darf_payments__period_first_day")
        ),
        sa.CheckConstraint(
            "paid_on >= period", name=op.f("ck_darf_payments__paid_after_period_start")
        ),
        sa.CheckConstraint("principal > 0", name=op.f("ck_darf_payments__principal_positive")),
        sa.CheckConstraint("fine >= 0", name=op.f("ck_darf_payments__fine_not_negative")),
        sa.CheckConstraint(
            "interest >= 0", name=op.f("ck_darf_payments__interest_not_negative")
        ),
        sa.CheckConstraint("currency = 'BRL'", name=op.f("ck_darf_payments__currency_brl")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_darf_payments__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_darf_payments")),
        sa.UniqueConstraint("user_id", "period", name=op.f("uq_darf_payments__user_id_period")),
    )


def downgrade() -> None:
    op.drop_table("darf_payments")
