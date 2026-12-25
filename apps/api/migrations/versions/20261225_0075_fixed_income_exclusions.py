"""excluded imported fixed income lines: import_exclusions accepts kind fixed

Revision ID: 0075
Revises: 0073
Create Date: 2026-12-25 18:00:00

A fixed income line of the B3 statement (deposit, withdrawal or close) can now be deleted, alone
or with the whole holding, and stays remembered in `import_exclusions` (per portfolio), so
importing an overlapping statement does not bring it back. Only the CHECK on `kind` changes
('fixed' joins the others); no new column. The downgrade first drops the `fixed` rows, which the
old CHECK would refuse.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0075"
down_revision: str | None = "0073"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_import_exclusions__kind_valid"


def upgrade() -> None:
    op.drop_constraint(op.f(_CHECK), "import_exclusions", type_="check")
    op.create_check_constraint(
        op.f(_CHECK), "import_exclusions", "kind IN ('trade', 'income', 'event', 'fixed')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM import_exclusions WHERE kind = 'fixed'")
    op.drop_constraint(op.f(_CHECK), "import_exclusions", type_="check")
    op.create_check_constraint(op.f(_CHECK), "import_exclusions", "kind IN ('trade', 'income', 'event')")
