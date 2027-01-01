"""how much the person wants to buy each watched asset, from 1 to 5

Revision ID: 0116
Revises: 0115
Create Date: 2027-01-22 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0116"
down_revision: str | None = "0115"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "watchlist_items"
_CHECK = "ck_watchlist_items__priority_range"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("priority", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        op.f(_CHECK), _TABLE, "priority IS NULL OR priority BETWEEN 1 AND 5"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), _TABLE, type_="check")
    op.drop_column(_TABLE, "priority")
