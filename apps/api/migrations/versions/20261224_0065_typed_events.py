"""corporate events typed by the person and later confirmed by a statement

Revision ID: 0065
Revises: 0064
Create Date: 2026-12-24 17:00:00

`corporate_events.typed_quantity`: the event was entered by hand (or through the event
search) and a B3 statement brought the same one. From then on the row belongs to that
import (`import_id`), with the quantity of the file, fraction included; this column keeps
what the person had entered, so that undoing the import gives it back instead of deleting
it. Null in every other row. The downgrade drops the column: a confirmed event becomes an
ordinary imported one, and undoing its import would then delete it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0065"
down_revision: str | None = "0064"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_corporate_events__typed_quantity_confirmed"


def upgrade() -> None:
    op.add_column("corporate_events", sa.Column("typed_quantity", sa.Numeric(28, 10)))
    op.create_check_constraint(
        op.f(_CHECK),
        "corporate_events",
        "typed_quantity IS NULL OR (typed_quantity > 0 AND import_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), "corporate_events", type_="check")
    op.drop_column("corporate_events", "typed_quantity")
