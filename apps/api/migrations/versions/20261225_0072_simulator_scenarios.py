"""saved simulator scenarios: a name and the premises the person typed

Revision ID: 0072
Revises: 0071
Create Date: 2026-12-25 02:00:00

Only the premises are stored, never the result: the screen computes it again. `inputs` is a
validated JSON object with the money and rates as exact text.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0072"
down_revision: str | None = "0071"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "simulator_scenarios",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("inputs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_simulator_scenarios__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulator_scenarios")),
    )
    op.create_index(op.f("ix_simulator_scenarios__user_id"), "simulator_scenarios", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_simulator_scenarios__user_id"), table_name="simulator_scenarios")
    op.drop_table("simulator_scenarios")
