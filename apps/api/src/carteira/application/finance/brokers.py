"""O dinheiro que foi para a conta da corretora e o que voltou, pelas transferências ligadas.

Conta o lado de cá (a conta do dia a dia); o de lá é o mesmo dinheiro. Entre duas corretoras nada
saiu do investido. O outro lado pode ter caído noutro mês: a busca é pela ligação, não pela data.
"""

import uuid
from collections.abc import Collection

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.context import Finance
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.investment_matches import is_broker
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency


def broker_moves(
    fin: Finance, until: YearMonth, since: YearMonth | None = None
) -> list[tuple[uuid.UUID, FinanceTransactionRow]]:
    """(conta da corretora, lançamento da conta do dia a dia), em reais, até o fim de `until`."""
    accounts = fin.repo.accounts(fin.user_id)
    brokers = {
        a.id
        for a in accounts
        if a.kind != AccountKind.CREDIT_CARD.value and is_broker(a.institution, normalize(a.name))
    }
    daily = {
        a.id
        for a in accounts
        if a.id not in brokers
        and a.kind != AccountKind.CREDIT_CARD.value
        and a.currency == Currency.BRL.value
    }
    broker_of = _groups(fin, brokers)
    if not broker_of or not daily:
        return []
    return [
        (broker_of[row.transfer_id], row)
        for row in fin.repo.transactions_where(fin.user_id, transfer_ids=set(broker_of))
        if row.transfer_id is not None
        and row.account_id in daily
        and row.posted_on <= until.last_day()
        and (since is None or row.posted_on >= since.first_day())
    ]


def _groups(fin: Finance, brokers: Collection[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
    """Transferência -> a corretora dela."""
    return {
        row.transfer_id: broker
        for broker in sorted(brokers, key=str)
        for row in fin.repo.transactions_where(fin.user_id, account_id=broker)
        if row.transfer_id is not None
    }
