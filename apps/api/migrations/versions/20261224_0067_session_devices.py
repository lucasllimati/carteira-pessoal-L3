"""connected devices: sessions get a public id, last use and a short device label

Revision ID: 0067
Revises: 0066
Create Date: 2026-12-24 09:00:00

The account page lists the open sessions so the person can end one. `id` names a session in
the API (the primary key is the hash of the cookie token and must never leave the server),
`last_seen_at` is refreshed at most once an hour and `device` is a label from a fixed list
("Chrome no Windows"), never the raw User-Agent. Sessions already open get a random id, the
moment of the last change as last use and no label.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0067"
down_revision: str | None = "0066"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "sessions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
    )
    op.add_column(
        "sessions",
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column("sessions", sa.Column("device", sa.String(length=40), nullable=True))
    op.execute("UPDATE sessions SET last_seen_at = updated_at")
    op.create_unique_constraint(op.f("uq_sessions__id"), "sessions", ["id"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_sessions__id"), "sessions", type_="unique")
    op.drop_column("sessions", "device")
    op.drop_column("sessions", "last_seen_at")
    op.drop_column("sessions", "id")
