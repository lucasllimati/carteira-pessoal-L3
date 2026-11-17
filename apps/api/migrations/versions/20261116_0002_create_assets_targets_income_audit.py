"""create user asset classes, targets, income and audit

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-16 20:29:25.241435
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('allocation_targets',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('asset_class', sa.String(length=24), nullable=False),
    sa.Column('target_pct', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("asset_class IN ('acoes', 'fiis', 'etfs', 'bdrs', 'stocks', 'etfs_exterior', 'reits', 'outros')", name=op.f('ck_allocation_targets__asset_class_valid')),
    sa.CheckConstraint("currency IN ('BRL', 'USD')", name=op.f('ck_allocation_targets__currency_valid')),
    sa.CheckConstraint('target_pct >= 0 AND target_pct <= 100', name=op.f('ck_allocation_targets__target_pct_range')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_allocation_targets__user_id__users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'currency', 'asset_class', name=op.f('pk_allocation_targets'))
    )
    op.create_table('user_asset_classes',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('ticker', sa.String(length=12), nullable=False),
    sa.Column('asset_class', sa.String(length=24), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("asset_class IN ('acoes', 'fiis', 'etfs', 'bdrs', 'stocks', 'etfs_exterior', 'reits', 'outros')", name=op.f('ck_user_asset_classes__asset_class_valid')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_asset_classes__user_id__users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'ticker', name=op.f('pk_user_asset_classes'))
    )
    op.create_table('audit_events',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('action', sa.String(length=48), nullable=False),
    sa.Column('detail', sa.String(length=200), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_audit_events__user_id__users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_events'))
    )
    op.create_index(op.f('ix_audit_events__user_id_created_at'), 'audit_events', ['user_id', 'created_at'], unique=False)
    op.create_table('income_events',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('import_id', sa.Uuid(), nullable=True),
    sa.Column('ticker', sa.String(length=12), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('pay_date', sa.Date(), nullable=False),
    sa.Column('ex_date', sa.Date(), nullable=True),
    sa.Column('quantity', sa.Numeric(precision=28, scale=10), nullable=True),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('dedupe_key', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency IN ('BRL', 'USD')", name=op.f('ck_income_events__currency_valid')),
    sa.CheckConstraint("kind IN ('dividendo', 'jcp', 'rendimento', 'outro')", name=op.f('ck_income_events__kind_valid')),
    sa.CheckConstraint('amount > 0', name=op.f('ck_income_events__amount_positive')),
    sa.CheckConstraint('ex_date IS NULL OR ex_date <= pay_date', name=op.f('ck_income_events__ex_date_before_payment')),
    sa.CheckConstraint('quantity IS NULL OR quantity > 0', name=op.f('ck_income_events__quantity_positive')),
    sa.ForeignKeyConstraint(['import_id'], ['imports.id'], name=op.f('fk_income_events__import_id__imports'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_income_events__user_id__users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_income_events')),
    sa.UniqueConstraint('user_id', 'dedupe_key', name=op.f('uq_income_events__user_id_dedupe_key'))
    )
    op.create_index(op.f('ix_income_events__user_id_pay_date'), 'income_events', ['user_id', 'pay_date'], unique=False)
    op.create_index(op.f('ix_income_events__import_id'), 'income_events', ['import_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_income_events__import_id'), table_name='income_events')
    op.drop_index(op.f('ix_income_events__user_id_pay_date'), table_name='income_events')
    op.drop_table('income_events')
    op.drop_index(op.f('ix_audit_events__user_id_created_at'), table_name='audit_events')
    op.drop_table('audit_events')
    op.drop_table('user_asset_classes')
    op.drop_table('allocation_targets')
