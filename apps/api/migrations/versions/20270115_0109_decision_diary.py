"""purchase reasons become a decision diary

Revision ID: 0109
Revises: 0108
Create Date: 2027-01-15 12:00:00

What was decided (buy, sell, hold), the days to wait before acting, what would make the person
leave, and how the decision turned out. Reasons already written are purchases that were made.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0109"
down_revision: str | None = "0108"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "purchase_reasons"
_CHECKS = {
    "action_valid": "action IN ('buy', 'sell', 'hold')",
    "state_valid": "state IN ('done', 'waiting', 'dropped')",
    "waiting_has_day": "state <> 'waiting' OR wait_until IS NOT NULL",
    "verdict_valid": "verdict IS NULL OR verdict IN ('right', 'partly', 'wrong')",
    "review_complete": "(verdict IS NULL) = (reviewed_on IS NULL)",
}


def upgrade() -> None:
    for column in (
        sa.Column("action", sa.String(4), server_default="buy", nullable=False),
        sa.Column("state", sa.String(7), server_default="done", nullable=False),
        sa.Column("wait_until", sa.Date(), nullable=True),
        sa.Column("exit_rule", sa.String(300), nullable=True),
        sa.Column("verdict", sa.String(6), nullable=True),
        sa.Column("lesson", sa.String(500), nullable=True),
        sa.Column("reviewed_on", sa.Date(), nullable=True),
    ):
        op.add_column(_TABLE, column)
    for name, rule in _CHECKS.items():
        op.create_check_constraint(op.f(f"ck_{_TABLE}__{name}"), _TABLE, rule)


def downgrade() -> None:
    # A versão antiga só conhece compra feita: o resto não tem como ficar.
    op.execute("DELETE FROM purchase_reasons WHERE action <> 'buy' OR state <> 'done'")
    for name in _CHECKS:
        op.drop_constraint(op.f(f"ck_{_TABLE}__{name}"), _TABLE, type_="check")
    for column in (
        "reviewed_on",
        "lesson",
        "verdict",
        "exit_rule",
        "wait_until",
        "state",
        "action",
    ):
        op.drop_column(_TABLE, column)
