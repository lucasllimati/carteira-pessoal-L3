"""watchlist price to book: the highest P/VP the person accepts, to be warned below it

Revision ID: 0082
Revises: 0081
Create Date: 2026-12-26 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0082"
down_revision: str | None = "0081"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_watchlist_items__max_price_to_book_positive"


def upgrade() -> None:
    op.add_column(
        "watchlist_items", sa.Column("max_price_to_book", sa.Numeric(6, 2), nullable=True)
    )
    op.create_check_constraint(
        op.f(_CHECK), "watchlist_items", "max_price_to_book IS NULL OR max_price_to_book > 0"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), "watchlist_items", type_="check")
    op.drop_column("watchlist_items", "max_price_to_book")
