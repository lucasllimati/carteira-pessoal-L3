"""reference date of an entry and purchases taken out of an invoice payment

Revision ID: 0110
Revises: 0109
Create Date: 2027-01-16 12:00:00

`reference_on` says when it really happened and changes no total. A purchase inside an invoice
paid as a whole may become an entry of its own: a balancing line in the same account, linked to
the payment, keeps balances and totals right. It goes away with the purchase or the payment.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0110"
down_revision: str | None = "0109"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENTRIES = "finance_transactions"
_CHANGES = "finance_entry_changes"
_CHECK = "ck_finance_transactions__split_complete"
_UNIQUE = "uq_finance_transactions__user_id_split_purchase_id"
_INDEX = "ix_finance_transactions__user_id_split_payment_id"
_LINKS = {
    "fk_finance_transactions__split_purchase": "split_purchase_id",
    "fk_finance_transactions__split_payment": "split_payment_id",
}
# Como na 0107, que não muda mais.
_FIELDS = (
    "account_id",
    "posted_on",
    "amount",
    "category_id",
    "subcategory_id",
    "is_fixed",
    "own_share",
    "invoice_month",
    "transfer_id",
    "reconciled",
)
_SEALED = ("description", "title", "note")


def _keep_changes(fields: Sequence[str]) -> None:
    """O gatilho do histórico, com estes campos. Só nomes fixos deste arquivo entram no texto."""
    values = ",\n".join(
        [f"            ('{name}', OLD.{name}::text, NEW.{name}::text)" for name in fields]
        + ["            ('tags', array_to_string(OLD.tags, ', '), array_to_string(NEW.tags, ', '))"]
    )
    texts = ",\n".join(
        f"            ('{name}', OLD.{name} IS DISTINCT FROM NEW.{name})" for name in _SEALED
    )
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION finance_keep_changes() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF current_setting('carteira.quiet', true) = 'on' THEN
            RETURN NULL;
          END IF;
          INSERT INTO {_CHANGES} (user_id, transaction_id, field, before, after)
          SELECT NEW.user_id, NEW.id, f.name, f.old, f.new FROM (VALUES
{values}
          ) AS f(name, old, new) WHERE f.old IS DISTINCT FROM f.new
          UNION ALL
          SELECT NEW.user_id, NEW.id, t.name, NULL, NULL FROM (VALUES
{texts}
          ) AS t(name, changed) WHERE t.changed;
          RETURN NULL;
        END $$
        """  # noqa: S608 - sem entrada de fora
    )


def upgrade() -> None:
    op.add_column(_ENTRIES, sa.Column("reference_on", sa.Date(), nullable=True))
    for name, column in _LINKS.items():
        op.add_column(_ENTRIES, sa.Column(column, sa.Uuid(), nullable=True))
        op.create_foreign_key(
            name, _ENTRIES, _ENTRIES, ["user_id", column], ["user_id", "id"], ondelete="CASCADE"
        )
    op.create_check_constraint(
        op.f(_CHECK),
        _ENTRIES,
        "(split_purchase_id IS NULL) = (split_payment_id IS NULL) "
        "AND (split_purchase_id IS NULL OR amount > 0)",
    )
    op.create_index(
        _UNIQUE,
        _ENTRIES,
        ["user_id", "split_purchase_id"],
        unique=True,
        postgresql_where=sa.text("split_purchase_id IS NOT NULL"),
    )
    op.create_index(
        _INDEX,
        _ENTRIES,
        ["user_id", "split_payment_id"],
        postgresql_where=sa.text("split_payment_id IS NOT NULL"),
    )
    _keep_changes((*_FIELDS, "reference_on"))


def downgrade() -> None:
    # Sem as colunas, a linha que compensa viraria uma renda solta.
    op.execute("DELETE FROM finance_transactions WHERE split_purchase_id IS NOT NULL")
    op.execute("DELETE FROM finance_entry_changes WHERE field = 'reference_on'")
    _keep_changes(_FIELDS)
    op.drop_index(_INDEX, _ENTRIES)
    op.drop_index(_UNIQUE, _ENTRIES)
    op.drop_constraint(op.f(_CHECK), _ENTRIES, type_="check")
    for name, column in reversed(_LINKS.items()):
        op.drop_constraint(name, _ENTRIES, type_="foreignkey")
        op.drop_column(_ENTRIES, column)
    op.drop_column(_ENTRIES, "reference_on")
