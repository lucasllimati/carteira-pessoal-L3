"""history of changes of each finance entry

Revision ID: 0107
Revises: 0106
Create Date: 2027-01-13 12:00:00

A trigger writes one line per changed field, so nothing escapes: screen, rules, imports and bulk
updates. The sealed texts (name, note, description) only say that they changed. Rotating the
master key rewrites those texts without changing them: it sets `carteira.quiet` and leaves no line.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0107"
down_revision: str | None = "0106"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_entry_changes"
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
_VALUES = ",\n".join(
    [f"            ('{name}', OLD.{name}::text, NEW.{name}::text)" for name in _FIELDS]
    + ["            ('tags', array_to_string(OLD.tags, ', '), array_to_string(NEW.tags, ', '))"]
)
_TEXTS = ",\n".join(
    f"            ('{name}', OLD.{name} IS DISTINCT FROM NEW.{name})" for name in _SEALED
)


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column(
            "changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("field", sa.String(16), nullable=False),
        sa.Column("before", sa.Text(), nullable=True),
        sa.Column("after", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{_TABLE}")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{_TABLE}__user_id__users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "transaction_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name=op.f(f"fk_{_TABLE}__user_id_transaction_id__finance_transactions"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f(f"ix_{_TABLE}__user_id_transaction_id"), _TABLE, ["user_id", "transaction_id"]
    )
    # Só nomes fixos deste arquivo entram no texto.
    op.execute(
        f"""
        CREATE FUNCTION finance_keep_changes() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF current_setting('carteira.quiet', true) = 'on' THEN
            RETURN NULL;
          END IF;
          INSERT INTO {_TABLE} (user_id, transaction_id, field, before, after)
          SELECT NEW.user_id, NEW.id, f.name, f.old, f.new FROM (VALUES
{_VALUES}
          ) AS f(name, old, new) WHERE f.old IS DISTINCT FROM f.new
          UNION ALL
          SELECT NEW.user_id, NEW.id, t.name, NULL, NULL FROM (VALUES
{_TEXTS}
          ) AS t(name, changed) WHERE t.changed;
          RETURN NULL;
        END $$
        """  # noqa: S608 - sem entrada de fora
    )
    op.execute(
        "CREATE TRIGGER finance_keep_changes AFTER UPDATE ON finance_transactions "
        "FOR EACH ROW EXECUTE FUNCTION finance_keep_changes()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER finance_keep_changes ON finance_transactions")
    op.execute("DROP FUNCTION finance_keep_changes()")
    op.drop_table(_TABLE)
