"""Patrimônio em reais ao fim dos últimos 13 meses (`domain/net_worth.py`): o atual, os 11
antes dele e o mesmo mês do ano passado, para comparar.

Bolsa e investimentos por valor são os da carteira em uso; contas e cartões são da
pessoa. Nada é decifrado: só somas e datas.
"""

import uuid
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.repositories import HoldingRepository, LedgerRepository
from carteira.application.history import load_history
from carteira.application.holdings import list_holdings
from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.money import Currency
from carteira.domain.net_worth import AccountHistory, NetWorthPoint, net_worth_by_month

MONTHS = 13


def load_net_worth(
    ledger: LedgerRepository,
    holdings: HoldingRepository,
    finance: FinanceRepository,
    user_id: uuid.UUID,
    today: date,
) -> list[NetWorthPoint]:
    current = YearMonth.from_date(today)
    months = month_range(current.shift(1 - MONTHS), current)
    invested = {
        flow.month: flow.invested.amount
        for flow in load_history(ledger, user_id, today)
        if flow.currency is Currency.BRL
    }
    flows: dict[uuid.UUID, dict[YearMonth, Decimal]] = {}
    for account_id, first, total in finance.monthly_flows(user_id):
        flows.setdefault(account_id, {})[YearMonth.from_date(first)] = total
    accounts = [
        AccountHistory(
            card=row.kind == "credit_card",
            opening_date=row.opening_date,
            opening=row.opening_balance,
            flows=flows.get(row.id, {}),
        )
        for row in finance.accounts(user_id)
        if row.currency == Currency.BRL.value
    ]
    valued = [
        [e.entry for e in view.entries]
        for view in list_holdings(holdings, user_id)
        if view.currency is Currency.BRL
    ]
    points = net_worth_by_month(
        months, today=today, invested=invested, holdings=valued, accounts=accounts
    )
    # Antes de haver qualquer coisa não há patrimônio para mostrar.
    start = next(
        (i for i, p in enumerate(points) if p.invested or p.holdings or p.accounts or p.cards),
        len(points),
    )
    return points[start:]
