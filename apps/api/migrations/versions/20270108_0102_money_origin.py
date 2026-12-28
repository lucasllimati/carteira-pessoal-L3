"""which income paid each expense: the person's choice and the order

Revision ID: 0102
Revises: 0101
Create Date: 2027-01-08 12:00:00

The app says where the money of each expense came from by an order of income categories. The
person can change that order and choose the income of a given expense. No total changes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0102"
down_revision: str | None = "0101"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENTRIES, _CATEGORIES = "finance_transactions", "finance_categories"
_FK, _INDEX = "fk_finance_transactions__paid_by", "ix_finance_transactions__user_id_paid_by_id"


def upgrade() -> None:
    op.add_column(_ENTRIES, sa.Column("paid_by_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        _FK,
        _ENTRIES,
        _ENTRIES,
        ["user_id", "paid_by_id"],
        ["user_id", "id"],
        ondelete="SET NULL (paid_by_id)",
    )
    op.create_check_constraint(
        op.f("ck_finance_transactions__paid_by_of_expense"),
        _ENTRIES,
        "paid_by_id IS NULL OR amount < 0",
    )
    op.create_index(
        _INDEX,
        _ENTRIES,
        ["user_id", "paid_by_id"],
        postgresql_where=sa.text("paid_by_id IS NOT NULL"),
    )
    op.add_column(_CATEGORIES, sa.Column("pay_order", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_finance_categories__pay_order_valid"),
        _CATEGORIES,
        "pay_order IS NULL OR (kind = 'income' AND pay_order >= 0)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_finance_categories__pay_order_valid"), _CATEGORIES)
    op.drop_column(_CATEGORIES, "pay_order")
    op.drop_index(_INDEX, table_name=_ENTRIES)
    op.drop_constraint(op.f("ck_finance_transactions__paid_by_of_expense"), _ENTRIES)
    op.drop_constraint(_FK, _ENTRIES)
    op.drop_column(_ENTRIES, "paid_by_id")
