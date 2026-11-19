"""Chaves de deduplicação: SHA-256 dos campos naturais + ordem de ocorrência.

- Importação: itens idênticos no mesmo arquivo (duas compras iguais no mesmo dia)
  recebem ocorrências 1, 2, 3... na ordem do arquivo; reimportar gera as mesmas chaves.
- Lançamento manual: usa a primeira ocorrência ainda livre. Assim, importar depois um
  arquivo com o mesmo negócio não o duplica (a chave da ocorrência 1 já existe).

A fórmula das chaves de negociação não pode mudar: chaves já gravadas deixariam de
casar e uma reimportação duplicaria tudo.
"""

import hashlib
import uuid
from collections import Counter
from collections.abc import Callable, Iterable
from decimal import Decimal

from carteira.domain.errors import DomainError
from carteira.domain.holdings import HoldingEntry
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import CorporateEvent, Trade

MAX_OCCURRENCES = 1000
_BATCH = 50


class TooManyDuplicatesError(DomainError):
    """Lançamentos idênticos demais para o mesmo dia."""


def normalized(value: Decimal) -> str:
    return format(value.normalize(), "f")


def trade_fields(trade: Trade) -> tuple[str, ...]:
    return (
        trade.trade_date.isoformat(),
        trade.ticker,
        trade.side.value,
        normalized(trade.quantity),
        normalized(trade.unit_price.amount),
        normalized(trade.fees.amount),
        trade.unit_price.currency.value,
    )


def income_fields(event: IncomeEvent) -> tuple[str, ...]:
    return (
        "income",
        event.pay_date.isoformat(),
        event.ticker,
        event.kind.value,
        normalized(event.amount.amount),
        event.amount.currency.value,
    )


def event_fields(event: CorporateEvent) -> tuple[str, ...]:
    """Sem o custo por ação: informá-lo depois não pode duplicar o evento ao reimportar."""
    return (
        "event",
        event.event_date.isoformat(),
        event.ticker,
        event.kind.value,
        normalized(event.quantity),
        event.currency.value,
    )


def holding_entry_fields(holding_id: uuid.UUID, entry: HoldingEntry) -> tuple[str, ...]:
    return (
        "holding",
        str(holding_id),
        entry.entry_date.isoformat(),
        entry.kind.value,
        normalized(entry.amount.amount),
    )


def key_for(fields: tuple[str, ...], occurrence: int) -> str:
    payload = "|".join((*fields, str(occurrence)))
    return hashlib.sha256(payload.encode()).hexdigest()


def keys_in_order(items: Iterable[tuple[str, ...]]) -> list[str]:
    seen: Counter[tuple[str, ...]] = Counter()
    keys: list[str] = []
    for fields in items:
        seen[fields] += 1
        keys.append(key_for(fields, seen[fields]))
    return keys


def first_free_key(fields: tuple[str, ...], taken: Callable[[list[str]], set[str]]) -> str:
    """Primeira ocorrência livre; `taken` diz quais das chaves candidatas já existem."""
    for start in range(1, MAX_OCCURRENCES + 1, _BATCH):
        candidates = [key_for(fields, n) for n in range(start, start + _BATCH)]
        used = taken(candidates)
        for key in candidates:
            if key not in used:
                return key
    raise TooManyDuplicatesError("Há lançamentos idênticos demais nesta data.")
