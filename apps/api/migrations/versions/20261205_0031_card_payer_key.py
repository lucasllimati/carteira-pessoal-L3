"""the account that pays a card invoice must belong to the same person

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-05 18:00:00

`finance_accounts.payment_account_id` was only checked by the application. Values that point
to a missing account, or to another person's, are cleared before the key is created. The
downgrade drops the key; the cleared values do not come back.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KEY = "fk_finance_accounts__user_id__finance_accounts"


def upgrade() -> None:
    op.execute(
        """
        UPDATE finance_accounts AS card
        SET payment_account_id = NULL
        WHERE card.payment_account_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1
              FROM finance_accounts AS payer
              WHERE payer.user_id = card.user_id
                AND payer.id = card.payment_account_id
          )
        """
    )
    op.create_foreign_key(
        op.f(_KEY),
        "finance_accounts",
        "finance_accounts",
        ["user_id", "payment_account_id"],
        ["user_id", "id"],
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_KEY), "finance_accounts", type_="foreignkey")
