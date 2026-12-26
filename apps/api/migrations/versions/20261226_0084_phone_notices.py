"""phone notices: devices that asked for notices, and the notices already sent

Revision ID: 0084
Revises: 0083
Create Date: 2026-12-26 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0084"
down_revision: str | None = "0083"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    now = sa.text("now()")
    op.create_table(
        "phone_devices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint", sa.String(1000), nullable=False),
        sa.Column("label", sa.String(60), nullable=True),
        sa.Column("prices", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("checked_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_phone_devices")),
        sa.UniqueConstraint("endpoint", name=op.f("uq_phone_devices__endpoint")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_phone_devices__user_id__users"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(op.f("ix_phone_devices__user_id"), "phone_devices", ["user_id"])
    op.create_table(
        "phone_notices",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(80), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("url", sa.String(60), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "key", name=op.f("pk_phone_notices")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_phone_notices__user_id__users"),
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("phone_notices")
    op.drop_index(op.f("ix_phone_devices__user_id"), table_name="phone_devices")
    op.drop_table("phone_devices")
