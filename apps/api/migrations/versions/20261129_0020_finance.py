"""finance accounts, categories, imports, transactions and rules

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-29 15:38:56

Finanças F1 (ADR 0014), per person (not per investment portfolio): accounts, categories,
OFX imports, transactions and category rules. Composite FKs `(user_id, ...)` keep every
row pointing to an account, category or import of the same person. Transaction
descriptions and notes, rule patterns and the last 4 digits of the account number are
encrypted with the person's data key; the account number itself is only kept as an HMAC.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0020'
down_revision: str | None = '0019'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('finance_accounts',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('institution', sa.String(length=20), nullable=False),
    sa.Column('kind', sa.String(length=12), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('opening_balance', sa.Numeric(precision=20, scale=2), server_default='0', nullable=False),
    sa.Column('opening_date', sa.Date(), nullable=False),
    sa.Column('number_last4', sa.LargeBinary(), nullable=True),
    sa.Column('number_mac', sa.String(length=64), nullable=True),
    sa.Column('bank_balance', sa.Numeric(precision=20, scale=2), nullable=True),
    sa.Column('bank_balance_date', sa.Date(), nullable=True),
    sa.Column('is_archived', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency IN ('BRL', 'USD')", name=op.f('ck_finance_accounts__currency_valid')),
    sa.CheckConstraint("kind IN ('checking', 'savings', 'cash')", name=op.f('ck_finance_accounts__kind_valid')),
    sa.CheckConstraint('char_length(name) BETWEEN 1 AND 60', name=op.f('ck_finance_accounts__name_length')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_finance_accounts__user_id__users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finance_accounts')),
    sa.UniqueConstraint('user_id', 'id', name=op.f('uq_finance_accounts__user_id_id')),
    sa.UniqueConstraint('user_id', 'name', name=op.f('uq_finance_accounts__user_id_name'))
    )
    op.create_index(
        'uq_finance_accounts__user_id_number_mac',
        'finance_accounts',
        ['user_id', 'number_mac'],
        unique=True,
        postgresql_where=sa.text('number_mac IS NOT NULL'),
    )
    op.create_table('finance_categories',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=8), nullable=False),
    sa.Column('name', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('expense', 'income')", name=op.f('ck_finance_categories__kind_valid')),
    sa.CheckConstraint('char_length(name) BETWEEN 1 AND 40', name=op.f('ck_finance_categories__name_length')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_finance_categories__user_id__users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finance_categories')),
    sa.UniqueConstraint('user_id', 'id', name=op.f('uq_finance_categories__user_id_id')),
    sa.UniqueConstraint('user_id', 'kind', 'name', name=op.f('uq_finance_categories__user_id_kind_name'))
    )
    op.create_table('finance_imports',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('account_id', sa.Uuid(), nullable=False),
    sa.Column('file_name', sa.String(length=255), nullable=False),
    sa.Column('file_sha256', sa.String(length=64), nullable=False),
    sa.Column('rows_read', sa.Integer(), nullable=False),
    sa.Column('rows_inserted', sa.Integer(), nullable=False),
    sa.Column('saved_number_mac', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id', 'account_id'], ['finance_accounts.user_id', 'finance_accounts.id'], name=op.f('fk_finance_imports__user_id__finance_accounts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_finance_imports__user_id__users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finance_imports')),
    sa.UniqueConstraint('account_id', 'file_sha256', name=op.f('uq_finance_imports__account_id_file_sha256')),
    sa.UniqueConstraint('user_id', 'id', name=op.f('uq_finance_imports__user_id_id'))
    )
    op.create_index(op.f('ix_finance_imports__user_id'), 'finance_imports', ['user_id'], unique=False)
    op.create_table('finance_rules',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('pattern', sa.LargeBinary(), nullable=False),
    sa.Column('category_id', sa.Uuid(), nullable=False),
    sa.Column('account_id', sa.Uuid(), nullable=True),
    sa.Column('min_amount', sa.Numeric(precision=20, scale=2), nullable=True),
    sa.Column('max_amount', sa.Numeric(precision=20, scale=2), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('min_amount IS NULL OR max_amount IS NULL OR min_amount <= max_amount', name=op.f('ck_finance_rules__range_valid')),
    sa.ForeignKeyConstraint(['user_id', 'account_id'], ['finance_accounts.user_id', 'finance_accounts.id'], name=op.f('fk_finance_rules__user_id__finance_accounts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id', 'category_id'], ['finance_categories.user_id', 'finance_categories.id'], name=op.f('fk_finance_rules__user_id__finance_categories')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_finance_rules__user_id__users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finance_rules'))
    )
    op.create_index(op.f('ix_finance_rules__user_id'), 'finance_rules', ['user_id'], unique=False)
    op.create_table('finance_transactions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('account_id', sa.Uuid(), nullable=False),
    sa.Column('import_id', sa.Uuid(), nullable=True),
    sa.Column('posted_on', sa.Date(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('description', sa.LargeBinary(), nullable=False),
    sa.Column('note', sa.LargeBinary(), nullable=True),
    sa.Column('category_id', sa.Uuid(), nullable=True),
    sa.Column('category_source', sa.String(length=6), nullable=True),
    sa.Column('origin', sa.String(length=6), nullable=False),
    sa.Column('dedupe_key', sa.String(length=64), nullable=False),
    sa.Column('transfer_id', sa.Uuid(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("category_source IS NULL OR category_source IN ('rule', 'manual')", name=op.f('ck_finance_transactions__category_source_valid')),
    sa.CheckConstraint("origin IN ('manual', 'ofx')", name=op.f('ck_finance_transactions__origin_valid')),
    sa.CheckConstraint('amount <> 0', name=op.f('ck_finance_transactions__amount_not_zero')),
    sa.ForeignKeyConstraint(['user_id', 'account_id'], ['finance_accounts.user_id', 'finance_accounts.id'], name=op.f('fk_finance_transactions__user_id__finance_accounts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id', 'category_id'], ['finance_categories.user_id', 'finance_categories.id'], name=op.f('fk_finance_transactions__user_id__finance_categories')),
    sa.ForeignKeyConstraint(['user_id', 'import_id'], ['finance_imports.user_id', 'finance_imports.id'], name=op.f('fk_finance_transactions__user_id__finance_imports'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_finance_transactions__user_id__users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finance_transactions')),
    sa.UniqueConstraint('account_id', 'dedupe_key', name=op.f('uq_finance_transactions__account_id_dedupe_key'))
    )
    op.create_index(op.f('ix_finance_transactions__account_id_posted_on'), 'finance_transactions', ['account_id', 'posted_on'], unique=False)
    op.create_index(op.f('ix_finance_transactions__import_id'), 'finance_transactions', ['import_id'], unique=False)
    op.create_index(op.f('ix_finance_transactions__user_id_posted_on'), 'finance_transactions', ['user_id', 'posted_on'], unique=False)
    op.create_index(
        'ix_finance_transactions__user_id_transfer_id',
        'finance_transactions',
        ['user_id', 'transfer_id'],
        postgresql_where=sa.text('transfer_id IS NOT NULL'),
    )


def downgrade() -> None:
    op.drop_index('ix_finance_transactions__user_id_transfer_id', table_name='finance_transactions')
    op.drop_index(op.f('ix_finance_transactions__user_id_posted_on'), table_name='finance_transactions')
    op.drop_index(op.f('ix_finance_transactions__import_id'), table_name='finance_transactions')
    op.drop_index(op.f('ix_finance_transactions__account_id_posted_on'), table_name='finance_transactions')
    op.drop_table('finance_transactions')
    op.drop_index(op.f('ix_finance_rules__user_id'), table_name='finance_rules')
    op.drop_table('finance_rules')
    op.drop_index(op.f('ix_finance_imports__user_id'), table_name='finance_imports')
    op.drop_table('finance_imports')
    op.drop_table('finance_categories')
    op.drop_index('uq_finance_accounts__user_id_number_mac', table_name='finance_accounts')
    op.drop_table('finance_accounts')
