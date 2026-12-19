"""note adjust

Revision ID: 0056
Revises: 0055
Create Date: 2026-12-19 21:00:00

A note line with another quantity or price can be linked by hand to a nearby trade and,
if the person asks, correct it with the note's values (ADR 0028). `brokerage_note_fees`
keeps the quantity and price before and after, so undoing the note restores them. All four
are null when the note did not change them; the check keeps them null or filled together.
`brokerage_notes.left_out` counts the lines the person did not apply (not found, or a
subscription right the portfolio does not hold yet) and `rights_left_out` how many of them
are rights, so the list marks the note as pending. Existing notes get 0.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0056"
down_revision: str | None = "0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECK = "ck_brokerage_note_fees__adjusted_together"
COLUMNS = (
    ("previous_quantity", sa.Numeric(28, 10)),
    ("applied_quantity", sa.Numeric(28, 10)),
    ("previous_price", sa.Numeric(20, 8)),
    ("applied_price", sa.Numeric(20, 8)),
)
CONDITION = (
    "(previous_quantity IS NULL) = (applied_quantity IS NULL) "
    "AND (previous_quantity IS NULL) = (previous_price IS NULL) "
    "AND (previous_quantity IS NULL) = (applied_price IS NULL)"
)


COUNTS = ("left_out", "rights_left_out")


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.add_column("brokerage_note_fees", sa.Column(name, kind, nullable=True))
    op.create_check_constraint(op.f(CHECK), "brokerage_note_fees", CONDITION)
    for name in COUNTS:
        column = sa.Column(name, sa.Integer(), server_default=sa.text("0"), nullable=False)
        op.add_column("brokerage_notes", column)
    op.create_check_constraint(
        op.f("ck_brokerage_notes__left_out_counts"),
        "brokerage_notes",
        "rights_left_out >= 0 AND left_out >= rights_left_out",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_brokerage_notes__left_out_counts"), "brokerage_notes", "check")
    for name in reversed(COUNTS):
        op.drop_column("brokerage_notes", name)
    op.drop_constraint(op.f(CHECK), "brokerage_note_fees", type_="check")
    for name, _ in reversed(COLUMNS):
        op.drop_column("brokerage_note_fees", name)
