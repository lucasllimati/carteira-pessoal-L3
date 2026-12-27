"""subcategories, nature, fixed mark, parts of an entry and one debt per person

Revision ID: 0091
Revises: 0090
Create Date: 2026-12-28 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0091"
down_revision: str | None = "0090"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TX = "finance_transactions"
_SUB = "finance_subcategories"
_PARTS = "finance_transaction_parts"
_CATEGORIES = "finance_categories"
_NATURES = "('essential', 'lifestyle', 'growth', 'giving', 'fees', 'owed')"
_DEFAULTS = {
    "essential": (
        "Moradia",
        "Contas da casa",
        "Mercado",
        "Transporte",
        "Saúde",
        "Cuidados pessoais",
        "Pets",
        "Seguros",
    ),
    "lifestyle": ("Alimentação", "Lazer", "Compras", "Assinaturas", "Viagem"),
    "growth": ("Educação",),
    "giving": ("Presentes e doações",),
    "fees": ("Impostos e taxas",),
    "owed": ("Para terceiros (a receber)",),
}


def _stamps() -> list[sa.Column[object]]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.add_column(_CATEGORIES, sa.Column("nature", sa.String(length=9), nullable=True))
    op.create_check_constraint(
        op.f("ck_finance_categories__nature_valid"),
        _CATEGORIES,
        f"nature IS NULL OR (kind = 'expense' AND nature IN {_NATURES})",
    )
    table = sa.table(
        _CATEGORIES, sa.column("kind"), sa.column("name"), sa.column("nature", sa.String)
    )
    for nature, names in _DEFAULTS.items():
        op.execute(
            table.update()
            .where(table.c.kind == "expense", table.c.name.in_(names))
            .values(nature=nature)
        )

    op.create_table(
        _SUB,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("nature", sa.String(length=9), nullable=True),
        sa.Column("is_fixed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 40", name=op.f("ck_finance_subcategories__name_length")
        ),
        sa.CheckConstraint(
            f"nature IS NULL OR nature IN {_NATURES}",
            name=op.f("ck_finance_subcategories__nature_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_subcategories__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            name=op.f("fk_finance_subcategories__user_id_category_id__finance_categories"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_subcategories")),
        sa.UniqueConstraint(
            "user_id",
            "category_id",
            "id",
            name=op.f("uq_finance_subcategories__user_id_category_id_id"),
        ),
        sa.UniqueConstraint(
            "user_id",
            "category_id",
            "name",
            name=op.f("uq_finance_subcategories__user_id_category_id_name"),
        ),
    )

    op.add_column(_TX, sa.Column("subcategory_id", sa.Uuid(), nullable=True))
    op.add_column(_TX, sa.Column("is_fixed", sa.Boolean(), nullable=True))
    op.create_foreign_key(
        op.f("fk_finance_transactions__subcategory"),
        _TX,
        _SUB,
        ["user_id", "category_id", "subcategory_id"],
        ["user_id", "category_id", "id"],
    )
    op.create_check_constraint(
        op.f("ck_finance_transactions__subcategory_needs_category"),
        _TX,
        "subcategory_id IS NULL OR category_id IS NOT NULL",
    )

    op.create_table(
        _PARTS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("subcategory_id", sa.Uuid(), nullable=True),
        sa.Column("amount", sa.Numeric(20, 2), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            "amount > 0", name=op.f("ck_finance_transaction_parts__amount_positive")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_transaction_parts__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "transaction_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name=op.f("fk_finance_transaction_parts__transaction"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            name=op.f("fk_finance_transaction_parts__category"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id", "subcategory_id"],
            [
                "finance_subcategories.user_id",
                "finance_subcategories.category_id",
                "finance_subcategories.id",
            ],
            name=op.f("fk_finance_transaction_parts__subcategory"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_transaction_parts")),
    )
    op.create_index(
        op.f("ix_finance_transaction_parts__user_id_transaction_id"),
        _PARTS,
        ["user_id", "transaction_id"],
    )

    op.add_column("finance_receivables", sa.Column("share", sa.Numeric(20, 2), nullable=True))
    op.create_check_constraint(
        op.f("ck_finance_receivables__share_of_expense"),
        "finance_receivables",
        "share IS NULL OR (share > 0 AND expense_id IS NOT NULL)",
    )
    op.drop_constraint(
        op.f("uq_finance_receivables__expense_id"), "finance_receivables", type_="unique"
    )


def downgrade() -> None:
    # Volta a caber um lembrete por gasto: fica o mais antigo.
    op.execute(
        "DELETE FROM finance_receivables a USING finance_receivables b"
        " WHERE a.expense_id = b.expense_id AND (a.created_at, a.id) > (b.created_at, b.id)"
    )
    op.create_unique_constraint(
        op.f("uq_finance_receivables__expense_id"), "finance_receivables", ["expense_id"]
    )
    op.drop_constraint(
        op.f("ck_finance_receivables__share_of_expense"), "finance_receivables", type_="check"
    )
    op.drop_column("finance_receivables", "share")
    op.drop_table(_PARTS)
    op.drop_constraint(
        op.f("ck_finance_transactions__subcategory_needs_category"), _TX, type_="check"
    )
    op.drop_constraint(op.f("fk_finance_transactions__subcategory"), _TX, type_="foreignkey")
    op.drop_column(_TX, "is_fixed")
    op.drop_column(_TX, "subcategory_id")
    op.drop_table(_SUB)
    op.drop_constraint(op.f("ck_finance_categories__nature_valid"), _CATEGORIES, type_="check")
    op.drop_column(_CATEGORIES, "nature")
