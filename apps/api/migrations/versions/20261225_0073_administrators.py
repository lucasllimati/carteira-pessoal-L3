"""administrators: who may open the Administration screen, and until when it is unlocked

Revision ID: 0073
Revises: 0072
Create Date: 2026-12-25 12:00:00

`users.is_admin` is only set by the command line (`admin grant-admin`). `sessions.admin_until`
belongs to one session: the screen opens with the password and the second step, for minutes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0073"
down_revision: str | None = "0072"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("sessions", sa.Column("admin_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("sessions", "admin_until")
    op.drop_column("users", "is_admin")
