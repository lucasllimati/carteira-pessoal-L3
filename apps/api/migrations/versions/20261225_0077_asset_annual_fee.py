"""asset annual fee: the yearly management fee of an ETF or fund, typed by the person

Revision ID: 0077
Revises: 0076
Create Date: 2026-12-25 20:00:00

Number 0075 belongs to another change in progress.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0077"
down_revision: str | None = "0076"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_asset_profiles", sa.Column("annual_fee_pct", sa.Numeric(7, 4), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_user_asset_profiles_annual_fee_range"),
        "user_asset_profiles",
        "annual_fee_pct IS NULL OR (annual_fee_pct >= 0 AND annual_fee_pct <= 20)",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_user_asset_profiles_annual_fee_range"), "user_asset_profiles", type_="check"
    )
    op.drop_column("user_asset_profiles", "annual_fee_pct")
