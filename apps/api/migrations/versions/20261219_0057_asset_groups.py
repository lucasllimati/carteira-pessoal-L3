"""asset groups (a code counted with another in the income totals)

Revision ID: 0057
Revises: 0056
Create Date: 2026-12-19 23:00:00

ADR 0029: subscription rights and receipts (HGLG13) count with the main security
(HGLG11) in the income totals, automatically by the code's root. `asset_groups` keeps the
person's own choices: `ticker` counts with `parent_ticker`, or stays apart when both are
the same code. Per person, valid in every portfolio. Only the view changes; no ledger row
is touched.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0057"
down_revision: str | None = "0056"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "asset_groups",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("parent_ticker", sa.String(length=12), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_asset_groups__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "ticker", name=op.f("pk_asset_groups")),
    )


def downgrade() -> None:
    op.drop_table("asset_groups")
