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
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import date
from decimal import Decimal

from carteira.domain.errors import DomainError
from carteira.domain.holdings import HoldingEntry
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import CorporateEvent, Trade
from carteira.domain.portfolio.issues import LoanExit
from carteira.domain.portfolio.rights import RightsMove

MAX_OCCURRENCES = 1000
MAX_FILE_OCCURRENCES = 50_000  # um arquivo pode repetir a mesma linha até o teto de linhas
_BATCH = 50
_SPARE = 5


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
        # Só o reembolso leva a marca: as chaves já gravadas dos outros não mudam.
        *(("reimbursement",) if event.reimbursement else ()),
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


def rights_fields(move: RightsMove) -> tuple[str, ...]:
    return (
        "rights",
        move.day.isoformat(),
        move.ticker,
        move.kind.value,
        normalized(move.quantity),
        "" if move.unit_price is None else normalized(move.unit_price.amount),
    )


def loan_fields(out: LoanExit) -> tuple[str, ...]:
    return ("loan", out.day.isoformat(), out.ticker, normalized(out.quantity))


def holding_entry_fields(holding_id: uuid.UUID, entry: HoldingEntry) -> tuple[str, ...]:
    return (
        "holding",
        str(holding_id),
        entry.entry_date.isoformat(),
        entry.kind.value,
        normalized(entry.amount.amount),
    )


def statement_line_fields(source_ref: str, entry: HoldingEntry) -> tuple[str, ...]:
    """A linha do extrato pelo produto, não pelo investimento: apagado e criado de novo, ele
    tem outro id, e a linha que a pessoa excluiu tem de seguir reconhecida."""
    return (
        "holding-line",
        source_ref,
        entry.entry_date.isoformat(),
        entry.kind.value,
        normalized(entry.amount.amount),
    )


def key_for(fields: tuple[str, ...], occurrence: int) -> str:
    payload = "|".join((*fields, str(occurrence)))
    return hashlib.sha256(payload.encode()).hexdigest()


def yahoo_key(ticker: str, com_date: date) -> str:
    """Estimado pelo histórico do Yahoo (ADR 0025): sem o valor, que segue a posição."""
    return hashlib.sha256(f"yahoo|{ticker}|{com_date}".encode()).hexdigest()


def b3_com_key(ticker: str, com_date: date) -> str:
    """Marca do estimado da B3 que a pessoa excluiu: o Yahoo também não o traz de volta."""
    return hashlib.sha256(f"b3-com|{ticker}|{com_date}".encode()).hexdigest()


def keys_in_order(items: Iterable[tuple[str, ...]]) -> list[str]:
    seen: Counter[tuple[str, ...]] = Counter()
    keys: list[str] = []
    for fields in items:
        seen[fields] += 1
        keys.append(key_for(fields, seen[fields]))
    return keys


class Occurrences:
    """De chave para ocorrência (1, 2...) de campos iguais, sem refazer a conta a cada uma."""

    def __init__(self) -> None:
        self._known: dict[tuple[str, ...], dict[str, int]] = {}

    def of(self, fields: tuple[str, ...], key: str) -> int:
        found = self._known.setdefault(fields, {})
        while key not in found:
            number = len(found) + 1
            if number > MAX_FILE_OCCURRENCES:
                raise TooManyDuplicatesError("Há lançamentos idênticos demais nesta data.")
            found[key_for(fields, number)] = number
        return found[key]


def first_free_key(fields: tuple[str, ...], taken: Callable[[list[str]], set[str]]) -> str:
    """Primeira ocorrência livre; `taken` diz quais das chaves candidatas já existem."""
    for start in range(1, MAX_OCCURRENCES + 1, _BATCH):
        candidates = [key_for(fields, n) for n in range(start, start + _BATCH)]
        used = taken(candidates)
        for key in candidates:
            if key not in used:
                return key
    raise TooManyDuplicatesError("Há lançamentos idênticos demais nesta data.")


def free_keys(
    items: Sequence[tuple[str, ...]], taken: Callable[[list[str]], set[str]]
) -> list[str]:
    """`first_free_key` de um lote: uma chave livre por item, sem repetir no lote.

    As primeiras ocorrências de todos saem numa consulta; as demais só quando faltam.
    """
    sizes = {
        fields: min(total + _SPARE, MAX_OCCURRENCES) for fields, total in Counter(items).items()
    }
    first = {
        fields: [key_for(fields, n) for n in range(1, size + 1)] for fields, size in sizes.items()
    }
    used = taken([key for keys in first.values() for key in keys])

    def free(fields: tuple[str, ...]) -> Iterator[str]:
        yield from (key for key in first[fields] if key not in used)
        for start in range(sizes[fields] + 1, MAX_OCCURRENCES + 1, _BATCH):
            stop = min(start + _BATCH, MAX_OCCURRENCES + 1)
            more = [key_for(fields, n) for n in range(start, stop)]
            in_use = taken(more)
            yield from (key for key in more if key not in in_use)
        raise TooManyDuplicatesError("Há lançamentos idênticos demais nesta data.")

    sources = {fields: free(fields) for fields in sizes}
    return [next(sources[fields]) for fields in items]
