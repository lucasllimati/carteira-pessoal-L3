"""portfolios: portfolio_id required, composite FKs and keys per portfolio

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-22 12:20:39.453218

Contract step of 0010:
- `portfolio_id` NOT NULL with a composite FK `(user_id, portfolio_id)` to
  `portfolios(user_id, id)`: a row never points to another person's portfolio;
- dedupe keys, the imported file hash and the B3 product of a holding are unique per
  portfolio (the same statement fits in two portfolios), and so are the class
  targets and the asset settings (primary keys now start with `portfolio_id`);
- indexes start with `(user_id, portfolio_id)`: they serve the portfolio queries, the
  person-wide export and the cascade when the account is deleted.

Downgrade only with a single portfolio per person (otherwise it would merge them).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0011'
down_revision: str | None = '0010'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column('allocation_targets', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.create_index(op.f('ix_allocation_targets__user_id_portfolio_id'), 'allocation_targets', ['user_id', 'portfolio_id'], unique=False)
    op.create_foreign_key(op.f('fk_allocation_targets__user_id__portfolios'), 'allocation_targets', 'portfolios', ['user_id', 'portfolio_id'], ['user_id', 'id'], ondelete='CASCADE')
    op.alter_column('corporate_events', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.drop_index(op.f('ix_corporate_events__user_id_event_date'), table_name='corporate_events')
    op.drop_constraint(op.f('uq_corporate_events__user_id_dedupe_key'), 'corporate_events', type_='unique')
    op.create_index(op.f('ix_corporate_events__user_id_portfolio_id_event_date'), 'corporate_events', ['user_id', 'portfolio_id', 'event_date'], unique=False)
    op.create_unique_constraint(op.f('uq_corporate_events__portfolio_id_dedupe_key'), 'corporate_events', ['portfolio_id', 'dedupe_key'])
    op.create_foreign_key(op.f('fk_corporate_events__user_id__portfolios'), 'corporate_events', 'portfolios', ['user_id', 'portfolio_id'], ['user_id', 'id'], ondelete='CASCADE')
    op.alter_column('holding_entries', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.drop_index(op.f('ix_holding_entries__user_id'), table_name='holding_entries')
    op.drop_constraint(op.f('uq_holding_entries__user_id_dedupe_key'), 'holding_entries', type_='unique')
    op.create_index(op.f('ix_holding_entries__user_id_portfolio_id'), 'holding_entries', ['user_id', 'portfolio_id'], unique=False)
    op.create_unique_constraint(op.f('uq_holding_entries__portfolio_id_dedupe_key'), 'holding_entries', ['portfolio_id', 'dedupe_key'])
    op.create_foreign_key(op.f('fk_holding_entries__user_id__portfolios'), 'holding_entries', 'portfolios', ['user_id', 'portfolio_id'], ['user_id', 'id'], ondelete='CASCADE')
    op.alter_column('holdings', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.drop_index(op.f('ix_holdings__user_id'), table_name='holdings')
    op.drop_constraint(op.f('uq_holdings__user_id_source_ref'), 'holdings', type_='unique')
    op.create_index(op.f('ix_holdings__user_id_portfolio_id'), 'holdings', ['user_id', 'portfolio_id'], unique=False)
    op.create_unique_constraint(op.f('uq_holdings__portfolio_id_source_ref'), 'holdings', ['portfolio_id', 'source_ref'])
    op.create_foreign_key(op.f('fk_holdings__user_id__portfolios'), 'holdings', 'portfolios', ['user_id', 'portfolio_id'], ['user_id', 'id'], ondelete='CASCADE')
    op.alter_column('imports', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.drop_index(op.f('ix_imports__user_id'), table_name='imports')
    op.drop_constraint(op.f('uq_imports__user_id_file_sha256'), 'imports', type_='unique')
    op.create_index(op.f('ix_imports__user_id_portfolio_id'), 'imports', ['user_id', 'portfolio_id'], unique=False)
    op.create_unique_constraint(op.f('uq_imports__portfolio_id_file_sha256'), 'imports', ['portfolio_id', 'file_sha256'])
    op.create_foreign_key(op.f('fk_imports__user_id__portfolios'), 'imports', 'portfolios', ['user_id', 'portfolio_id'], ['user_id', 'id'], ondelete='CASCADE')
    op.alter_column('income_events', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.drop_index(op.f('ix_income_events__user_id_pay_date'), table_name='income_events')
    op.drop_constraint(op.f('uq_income_events__user_id_dedupe_key'), 'income_events', type_='unique')
    op.create_index(op.f('ix_income_events__user_id_portfolio_id_pay_date'), 'income_events', ['user_id', 'portfolio_id', 'pay_date'], unique=False)
    op.create_unique_constraint(op.f('uq_income_events__portfolio_id_dedupe_key'), 'income_events', ['portfolio_id', 'dedupe_key'])
    op.create_foreign_key(op.f('fk_income_events__user_id__portfolios'), 'income_events', 'portfolios', ['user_id', 'portfolio_id'], ['user_id', 'id'], ondelete='CASCADE')
    op.alter_column('trades', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.drop_index(op.f('ix_trades__user_id_ticker'), table_name='trades')
    op.drop_index(op.f('ix_trades__user_id_trade_date'), table_name='trades')
    op.drop_constraint(op.f('uq_trades__user_id_dedupe_key'), 'trades', type_='unique')
    op.create_index(op.f('ix_trades__user_id_portfolio_id_ticker'), 'trades', ['user_id', 'portfolio_id', 'ticker'], unique=False)
    op.create_index(op.f('ix_trades__user_id_portfolio_id_trade_date'), 'trades', ['user_id', 'portfolio_id', 'trade_date'], unique=False)
    op.create_unique_constraint(op.f('uq_trades__portfolio_id_dedupe_key'), 'trades', ['portfolio_id', 'dedupe_key'])
    op.create_foreign_key(op.f('fk_trades__user_id__portfolios'), 'trades', 'portfolios', ['user_id', 'portfolio_id'], ['user_id', 'id'], ondelete='CASCADE')
    op.alter_column('user_asset_settings', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.create_index(op.f('ix_user_asset_settings__user_id_portfolio_id'), 'user_asset_settings', ['user_id', 'portfolio_id'], unique=False)
    op.create_foreign_key(op.f('fk_user_asset_settings__user_id__portfolios'), 'user_asset_settings', 'portfolios', ['user_id', 'portfolio_id'], ['user_id', 'id'], ondelete='CASCADE')

    op.drop_constraint("pk_allocation_targets", "allocation_targets", type_="primary")
    op.create_primary_key(
        "pk_allocation_targets", "allocation_targets", ["portfolio_id", "currency", "asset_class"]
    )
    op.drop_constraint("pk_user_asset_settings", "user_asset_settings", type_="primary")
    op.create_primary_key("pk_user_asset_settings", "user_asset_settings", ["portfolio_id", "ticker"])

def downgrade() -> None:
    merged = op.get_bind().scalar(
        sa.text(
            "SELECT count(*) FROM (SELECT user_id FROM portfolios GROUP BY user_id "
            "HAVING count(*) > 1) AS many"
        )
    )
    if merged:
        msg = (
            f"{merged} pessoa(s) com mais de uma carteira: voltar para a 0010 juntaria "
            "carteiras diferentes. Apague as carteiras extras antes."
        )
        raise RuntimeError(msg)
    op.drop_constraint("pk_user_asset_settings", "user_asset_settings", type_="primary")
    op.create_primary_key("pk_user_asset_settings", "user_asset_settings", ["user_id", "ticker"])
    op.drop_constraint("pk_allocation_targets", "allocation_targets", type_="primary")
    op.create_primary_key(
        "pk_allocation_targets", "allocation_targets", ["user_id", "currency", "asset_class"]
    )
    op.drop_constraint(op.f('fk_user_asset_settings__user_id__portfolios'), 'user_asset_settings', type_='foreignkey')
    op.drop_index(op.f('ix_user_asset_settings__user_id_portfolio_id'), table_name='user_asset_settings')
    op.alter_column('user_asset_settings', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.drop_constraint(op.f('fk_trades__user_id__portfolios'), 'trades', type_='foreignkey')
    op.drop_constraint(op.f('uq_trades__portfolio_id_dedupe_key'), 'trades', type_='unique')
    op.drop_index(op.f('ix_trades__user_id_portfolio_id_trade_date'), table_name='trades')
    op.drop_index(op.f('ix_trades__user_id_portfolio_id_ticker'), table_name='trades')
    op.create_unique_constraint(op.f('uq_trades__user_id_dedupe_key'), 'trades', ['user_id', 'dedupe_key'], postgresql_nulls_not_distinct=False)
    op.create_index(op.f('ix_trades__user_id_trade_date'), 'trades', ['user_id', 'trade_date'], unique=False)
    op.create_index(op.f('ix_trades__user_id_ticker'), 'trades', ['user_id', 'ticker'], unique=False)
    op.alter_column('trades', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.drop_constraint(op.f('fk_income_events__user_id__portfolios'), 'income_events', type_='foreignkey')
    op.drop_constraint(op.f('uq_income_events__portfolio_id_dedupe_key'), 'income_events', type_='unique')
    op.drop_index(op.f('ix_income_events__user_id_portfolio_id_pay_date'), table_name='income_events')
    op.create_unique_constraint(op.f('uq_income_events__user_id_dedupe_key'), 'income_events', ['user_id', 'dedupe_key'], postgresql_nulls_not_distinct=False)
    op.create_index(op.f('ix_income_events__user_id_pay_date'), 'income_events', ['user_id', 'pay_date'], unique=False)
    op.alter_column('income_events', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.drop_constraint(op.f('fk_imports__user_id__portfolios'), 'imports', type_='foreignkey')
    op.drop_constraint(op.f('uq_imports__portfolio_id_file_sha256'), 'imports', type_='unique')
    op.drop_index(op.f('ix_imports__user_id_portfolio_id'), table_name='imports')
    op.create_unique_constraint(op.f('uq_imports__user_id_file_sha256'), 'imports', ['user_id', 'file_sha256'], postgresql_nulls_not_distinct=False)
    op.create_index(op.f('ix_imports__user_id'), 'imports', ['user_id'], unique=False)
    op.alter_column('imports', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.drop_constraint(op.f('fk_holdings__user_id__portfolios'), 'holdings', type_='foreignkey')
    op.drop_constraint(op.f('uq_holdings__portfolio_id_source_ref'), 'holdings', type_='unique')
    op.drop_index(op.f('ix_holdings__user_id_portfolio_id'), table_name='holdings')
    op.create_unique_constraint(op.f('uq_holdings__user_id_source_ref'), 'holdings', ['user_id', 'source_ref'], postgresql_nulls_not_distinct=False)
    op.create_index(op.f('ix_holdings__user_id'), 'holdings', ['user_id'], unique=False)
    op.alter_column('holdings', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.drop_constraint(op.f('fk_holding_entries__user_id__portfolios'), 'holding_entries', type_='foreignkey')
    op.drop_constraint(op.f('uq_holding_entries__portfolio_id_dedupe_key'), 'holding_entries', type_='unique')
    op.drop_index(op.f('ix_holding_entries__user_id_portfolio_id'), table_name='holding_entries')
    op.create_unique_constraint(op.f('uq_holding_entries__user_id_dedupe_key'), 'holding_entries', ['user_id', 'dedupe_key'], postgresql_nulls_not_distinct=False)
    op.create_index(op.f('ix_holding_entries__user_id'), 'holding_entries', ['user_id'], unique=False)
    op.alter_column('holding_entries', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.drop_constraint(op.f('fk_corporate_events__user_id__portfolios'), 'corporate_events', type_='foreignkey')
    op.drop_constraint(op.f('uq_corporate_events__portfolio_id_dedupe_key'), 'corporate_events', type_='unique')
    op.drop_index(op.f('ix_corporate_events__user_id_portfolio_id_event_date'), table_name='corporate_events')
    op.create_unique_constraint(op.f('uq_corporate_events__user_id_dedupe_key'), 'corporate_events', ['user_id', 'dedupe_key'], postgresql_nulls_not_distinct=False)
    op.create_index(op.f('ix_corporate_events__user_id_event_date'), 'corporate_events', ['user_id', 'event_date'], unique=False)
    op.alter_column('corporate_events', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.drop_constraint(op.f('fk_allocation_targets__user_id__portfolios'), 'allocation_targets', type_='foreignkey')
    op.drop_index(op.f('ix_allocation_targets__user_id_portfolio_id'), table_name='allocation_targets')
    op.alter_column('allocation_targets', 'portfolio_id',
               existing_type=sa.UUID(),
               nullable=True)
