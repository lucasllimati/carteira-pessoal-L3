"""Etiquetas e conferência dos lançamentos.

As etiquetas são rótulos curtos da pessoa (viagem, saúde), até 5 por lançamento; número
de conta, agência ou CPF não entram. A soma por ano ignora transferências.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.categorize import MAX_TAGS
from carteira.application.finance.context import Finance, FinanceNotFoundError
from carteira.application.finance.transactions import currencies
from carteira.application.holdings import clean_text, looks_like_account
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Currency

MAX_TAG = 24


@dataclass(frozen=True, slots=True)
class TagTotal:
    tag: str
    currency: Currency
    spent: Decimal
    received: Decimal
    count: int


def clean_tags(raw: Sequence[str]) -> list[str]:
    """Sem repetidas (maiúsculas não diferenciam), na ordem digitada."""
    found: dict[str, str] = {}
    for text in raw:
        try:
            tag = clean_text(text, "Etiqueta", MAX_TAG)
        except InvalidTransactionError as exc:
            raise InvalidFinanceInputError(str(exc)) from None
        if not tag:
            raise InvalidFinanceInputError("Etiqueta vazia.")
        if looks_like_account(tag):
            raise InvalidFinanceInputError("Etiqueta não leva número de conta, agência ou CPF.")
        found.setdefault(tag.casefold(), tag)
    if len(found) > MAX_TAGS:
        raise InvalidFinanceInputError(f"Até {MAX_TAGS} etiquetas por lançamento.")
    return list(found.values())


def set_marks(
    fin: Finance, transaction_id: uuid.UUID, tags: Sequence[str], *, reconciled: bool
) -> None:
    cleaned = clean_tags(tags)
    fin.repo.lock_user(fin.user_id)  # não corre com exclusão ou desfazer da importação
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    row.tags = cleaned
    row.reconciled = reconciled
    # Sem o texto das etiquetas: a atividade só registra que mudou.
    fin.audit.record(fin.user_id, "finance.transaction_marked", "etiquetas ou conferência")


def tag_totals(fin: Finance, year: int) -> list[TagTotal]:
    money = currencies(fin)
    names: dict[str, str] = {}
    sums: dict[tuple[str, Currency], tuple[Decimal, Decimal, int]] = {}
    rows = fin.repo.tagged_amounts(fin.user_id, start=date(year, 1, 1), end=date(year, 12, 31))
    # Do mais antigo ao mais novo: a grafia mostrada é a do primeiro uso no ano.
    for account_id, amount, tags in rows:
        for tag in tags:
            key = (tag.casefold(), money[account_id])
            names.setdefault(key[0], tag)
            spent, received, count = sums.get(key, (Decimal("0.00"), Decimal("0.00"), 0))
            if amount < 0:
                spent -= amount
            else:
                received += amount
            sums[key] = (spent, received, count + 1)
    found = [TagTotal(names[tag], currency, *values) for (tag, currency), values in sums.items()]
    return sorted(found, key=lambda t: (-t.spent, t.tag.casefold(), t.currency.value))
