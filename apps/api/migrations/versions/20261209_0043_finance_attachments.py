"""finance attachments (receipts)

Revision ID: 0043
Revises: 0041
Create Date: 2026-12-09 10:00:00

Receipts (PDF or image) attached to finance transactions. The content is sealed with the
person's data key (AES-256-GCM, `finance_attachments.content`); the uploaded file name is
never stored. A composite FK (user_id, transaction_id) keeps a receipt on a
transaction of the same person (new unique (user_id, id) on finance_transactions). Deleting the transaction or the person deletes the receipt (cascade). The
downgrade drops the table (and the receipts in it).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0043"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Alvo da FK composta: um comprovante só aponta para lançamento da mesma pessoa.
    op.create_unique_constraint(
        op.f("uq_finance_transactions__user_id_id"), "finance_transactions", ["user_id", "id"]
    )
    op.create_table(
        "finance_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=4), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('pdf', 'png', 'jpeg', 'webp')",
            name=op.f("ck_finance_attachments__kind_valid"),
        ),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 2097152", name=op.f("ck_finance_attachments__size_range")
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "transaction_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name=op.f("fk_finance_attachments__user_id__finance_transactions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_attachments__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_attachments")),
    )
    op.create_index(op.f("ix_finance_attachments__user_id"), "finance_attachments", ["user_id"])
    op.create_index(
        op.f("ix_finance_attachments__transaction_id"), "finance_attachments", ["transaction_id"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_finance_attachments__transaction_id"), table_name="finance_attachments")
    op.drop_index(op.f("ix_finance_attachments__user_id"), table_name="finance_attachments")
    op.drop_table("finance_attachments")
    op.drop_constraint(
        op.f("uq_finance_transactions__user_id_id"), "finance_transactions", type_="unique"
    )
