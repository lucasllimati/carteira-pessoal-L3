"""excluded imported corporate events: import_exclusions accepts kind event

Revision ID: 0063
Revises: 0062
Create Date: 2026-12-23 20:00:00

An imported corporate event (split, bonus, subscription from the B3 statement) can now be
deleted one by one. Like an imported trade or income, its `dedupe_key` stays in
`import_exclusions` (per portfolio) so importing the same file again does not bring it back.
Only the CHECK on `kind` changes ('event' joins 'trade' and 'income'); no new column. The
downgrade first drops the `event` rows, which the old CHECK would refuse.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0063"
down_revision: str | None = "0062"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_import_exclusions__kind_valid"


def upgrade() -> None:
    op.drop_constraint(op.f(_CHECK), "import_exclusions", type_="check")
    op.create_check_constraint(
        op.f(_CHECK), "import_exclusions", "kind IN ('trade', 'income', 'event')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM import_exclusions WHERE kind = 'event'")
    op.drop_constraint(op.f(_CHECK), "import_exclusions", type_="check")
    op.create_check_constraint(op.f(_CHECK), "import_exclusions", "kind IN ('trade', 'income')")
