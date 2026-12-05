"""read-only portfolio sharing between accounts

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-05 23:00:00

One row per access a person gives to another account over one portfolio. Deleting the
portfolio or either account removes the access. The downgrade drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "portfolio_shares",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("viewer_id", sa.Uuid(), nullable=False),
        sa.Column("allow_quotes", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("last_viewed_at", sa.DateTime(timezone=True), nullable=True),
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
            "viewer_id <> user_id", name=op.f("ck_portfolio_shares__viewer_is_someone_else")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_portfolio_shares__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["viewer_id"],
            ["users.id"],
            name=op.f("fk_portfolio_shares__viewer_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_portfolio_shares__user_id_portfolio_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_portfolio_shares")),
        sa.UniqueConstraint(
            "portfolio_id", "viewer_id", name=op.f("uq_portfolio_shares__portfolio_id_viewer_id")
        ),
    )
    op.create_index(op.f("ix_portfolio_shares__user_id"), "portfolio_shares", ["user_id"])
    op.create_index(op.f("ix_portfolio_shares__viewer_id"), "portfolio_shares", ["viewer_id"])


def downgrade() -> None:
    op.drop_table("portfolio_shares")
