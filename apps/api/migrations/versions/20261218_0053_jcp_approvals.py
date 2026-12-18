"""jcp approvals

Revision ID: 0053
Revises: 0052
Create Date: 2026-12-18 21:00:00

Approval date of each JCP in the public B3 announcement, per person (fiscal doubt 18): the
IRPF groups JCP by the credit year when it has one. Public data, no amounts; the downgrade
just drops the table (the next income search fills it again).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0053"
down_revision: str | None = "0052"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "jcp_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("pay_date", sa.Date(), nullable=False),
        sa.Column("approved_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "approved_on <= pay_date", name=op.f("ck_jcp_approvals__approved_before_payment")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_jcp_approvals__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jcp_approvals")),
        sa.UniqueConstraint(
            "user_id",
            "ticker",
            "pay_date",
            name=op.f("uq_jcp_approvals__user_id_ticker_pay_date"),
        ),
    )


def downgrade() -> None:
    op.drop_table("jcp_approvals")
