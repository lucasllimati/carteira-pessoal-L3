"""income announcements waiting for their record date

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-04 23:00:00

Public B3 announcements whose record date had not passed at the last search, per
portfolio. Rebuilt by every search, so the downgrade just drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "income_announcements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("rate", sa.Numeric(precision=24, scale=12), nullable=False),
        sa.Column("com_date", sa.Date(), nullable=False),
        sa.Column("pay_date", sa.Date(), nullable=False),
        sa.Column("approved_on", sa.Date()),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("rate > 0", name=op.f("ck_income_announcements__rate_positive")),
        sa.CheckConstraint(
            "kind IN ('dividendo', 'jcp', 'rendimento', 'outro')",
            name=op.f("ck_income_announcements__kind_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_income_announcements__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_income_announcements__user_id_portfolio_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_income_announcements")),
        sa.UniqueConstraint(
            "portfolio_id",
            "dedupe_key",
            name=op.f("uq_income_announcements__portfolio_id_dedupe_key"),
        ),
    )
    op.create_index(
        op.f("ix_income_announcements__user_id"), "income_announcements", ["user_id"]
    )


def downgrade() -> None:
    op.drop_table("income_announcements")
