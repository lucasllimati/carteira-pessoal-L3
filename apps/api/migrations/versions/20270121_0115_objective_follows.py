"""an objective can follow an asset, the fixed income or the spending of a category

Revision ID: 0115
Revises: 0114
Create Date: 2027-01-21 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0115"
down_revision: str | None = "0114"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "objectives"
_CHECKS = {
    "ck_objectives__follows_valid": (
        "follows IS NULL OR follows IN ('asset', 'fixed_income', 'spending')"
    ),
    "ck_objectives__one_origin": (
        "follows IS NULL OR (account_id IS NULL AND holding_id IS NULL)"
    ),
    "ck_objectives__ticker_of_asset": (
        "(ticker IS NOT NULL) = (COALESCE(follows, '') = 'asset')"
    ),
    "ck_objectives__category_of_spending": (
        "category_id IS NULL OR COALESCE(follows, '') = 'spending'"
    ),
}
_FK = "fk_objectives__user_id_category_id__finance_categories"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("follows", sa.String(12), nullable=True))
    op.add_column(_TABLE, sa.Column("ticker", sa.String(12), nullable=True))
    op.add_column(_TABLE, sa.Column("category_id", sa.Uuid(), nullable=True))
    for name, rule in _CHECKS.items():
        op.create_check_constraint(op.f(name), _TABLE, rule)
    op.create_foreign_key(
        op.f(_FK),
        _TABLE,
        "finance_categories",
        ["user_id", "category_id"],
        ["user_id", "id"],
        ondelete="SET NULL (category_id)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_FK), _TABLE, type_="foreignkey")
    for name in _CHECKS:
        op.drop_constraint(op.f(name), _TABLE, type_="check")
    op.drop_column(_TABLE, "category_id")
    op.drop_column(_TABLE, "ticker")
    op.drop_column(_TABLE, "follows")
