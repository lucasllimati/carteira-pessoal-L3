"""confirm that a sale and the purchase that followed it are real, not a loan

Revision ID: 0099
Revises: 0098
Create Date: 2027-01-05 12:00:00

The issues center now asks about a sale followed by a purchase with the same quantity and
price: usually shares that left for a loan and came back. Going back drops the answers, and
the question returns when the version does.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0099"
down_revision: str | None = "0098"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NAME = "ck_issue_confirmations__kind_valid"
_OLD = (
    "kind IN ('price_outlier', 'value_outlier', 'income_without_position', "
    "'income_quantity_mismatch'"
)


def upgrade() -> None:
    op.drop_constraint(op.f(_NAME), "issue_confirmations", type_="check")
    op.create_check_constraint(op.f(_NAME), "issue_confirmations", f"{_OLD}, 'round_trip')")


def downgrade() -> None:
    op.execute("DELETE FROM issue_confirmations WHERE kind = 'round_trip'")
    op.drop_constraint(op.f(_NAME), "issue_confirmations", type_="check")
    op.create_check_constraint(op.f(_NAME), "issue_confirmations", f"{_OLD})")
