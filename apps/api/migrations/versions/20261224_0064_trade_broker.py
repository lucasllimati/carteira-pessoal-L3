"""broker of each trade and sales accepted above the position

Revision ID: 0064
Revises: 0063
Create Date: 2026-12-24 15:00:00

`trades.institution`: the broker or bank where the trade was made (free text typed by the
person or the "Instituição" column of the B3 files), nullable: old rows have none until the
person fills it or sends the same file again. `trades.is_shortfall_accepted`: a sale the
person chose to save even though it is larger than the position, to correct later; only
sales can have it. The downgrade drops both columns; a ledger with such a sale would then
not close, so those rows are kept but the app of the older version refuses to compute them
until the missing purchase is entered.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0064"
down_revision: str | None = "0063"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_trades__shortfall_only_on_sales"


def upgrade() -> None:
    op.add_column("trades", sa.Column("institution", sa.String(80), nullable=True))
    op.add_column(
        "trades",
        sa.Column("is_shortfall_accepted", sa.Boolean(), server_default="false", nullable=False),
    )
    op.create_check_constraint(
        op.f(_CHECK), "trades", "side = 'sell' OR NOT is_shortfall_accepted"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), "trades", type_="check")
    op.drop_column("trades", "is_shortfall_accepted")
    op.drop_column("trades", "institution")
