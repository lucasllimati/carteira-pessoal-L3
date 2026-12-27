"""rules also set name, subcategory, tags and checked; automatic category

Revision ID: 0092
Revises: 0091
Create Date: 2026-12-29 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0092"
down_revision: str | None = "0091"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TX = "finance_transactions"
_RULES = "finance_rules"
_SOURCE = "ck_finance_transactions__category_source_valid"


def upgrade() -> None:
    op.add_column(_RULES, sa.Column("title", sa.LargeBinary(), nullable=True))
    op.add_column(_RULES, sa.Column("subcategory_id", sa.Uuid(), nullable=True))
    op.add_column(
        _RULES,
        sa.Column("tags", sa.ARRAY(sa.String(length=24)), server_default="{}", nullable=False),
    )
    op.add_column(
        _RULES,
        sa.Column("reconciled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_foreign_key(
        op.f("fk_finance_rules__subcategory"),
        _RULES,
        "finance_subcategories",
        ["user_id", "category_id", "subcategory_id"],
        ["user_id", "category_id", "id"],
    )
    op.drop_constraint(op.f(_SOURCE), _TX, type_="check")
    op.create_check_constraint(
        op.f(_SOURCE), _TX, "category_source IS NULL OR category_source IN ('rule', 'manual', 'auto')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_SOURCE), _TX, type_="check")
    # A categoria que o app deu sozinho continua, como se viesse de regra.
    op.execute("UPDATE finance_transactions SET category_source = 'rule' WHERE category_source = 'auto'")
    op.create_check_constraint(
        op.f(_SOURCE), _TX, "category_source IS NULL OR category_source IN ('rule', 'manual')"
    )
    op.drop_constraint(op.f("fk_finance_rules__subcategory"), _RULES, type_="foreignkey")
    for column in ("reconciled", "tags", "subcategory_id", "title"):
        op.drop_column(_RULES, column)
