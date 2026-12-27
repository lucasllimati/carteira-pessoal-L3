"""Tetos por pessoa e faixas de valores que cabem nas colunas do banco.

Uso pessoal/familiar: os tetos protegem a API de listas e cálculos gigantes. Valem
para a pessoa inteira, somando todas as carteiras (ADR 0009): mais carteiras não
multiplicam o espaço nem o tamanho da exportação. As faixas
espelham as colunas NUMERIC (ver `models.py`): mais casas decimais seriam arredondadas
em silêncio pelo banco (ou virariam 0 e quebrariam o CHECK > 0).
"""

from collections.abc import Iterable
from decimal import Decimal

from carteira.domain.errors import DomainError
from carteira.domain.holdings import HoldingEntry
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import CorporateEvent, Trade
from carteira.domain.portfolio.rights import RightsMove

MAX_TRADES_PER_USER = 50_000
MAX_INCOME_PER_USER = 50_000
# Parte do teto que os estimados do Yahoo podem ocupar: o resto fica para os reais.
MAX_HISTORY_INCOME_PER_USER = 15_000
# Linhas de arquivo excluídas (só a chave): o que a exportação e a importação carregam.
MAX_IMPORT_EXCLUSIONS_PER_USER = 100_000
MAX_EVENTS_PER_USER = 10_000
MAX_HOLDINGS_PER_USER = 500
MAX_HOLDING_ENTRIES_PER_USER = 50_000
# Movimentos de direitos e recibos de subscrição (ADR 0030).
MAX_RIGHTS_MOVES_PER_USER = 10_000
# Saídas de empréstimo sem volta no mesmo arquivo (`loan_exits`).
MAX_LOAN_EXITS_PER_USER = 10_000

# Parte inteira de cada coluna.
_MAX_QUANTITY = Decimal(10) ** 18
_MAX_UNIT_PRICE = Decimal(10) ** 12
_MAX_MONEY = Decimal(10) ** 18
_MAX_PER_SHARE = Decimal(10) ** 10  # NUMERIC(20,10)
# Casas decimais: NUMERIC(28,10), (20,8) e (20,2).
_QUANTITY_PLACES = Decimal("1e-10")
_PRICE_PLACES = Decimal("1e-8")
_CENT = Decimal("0.01")


class ValueOutOfRangeError(DomainError):
    """Valor que não cabe nas colunas do banco."""


class AccountLimitError(DomainError):
    """A pessoa passaria do limite de itens (somando todas as carteiras)."""


def require_room(current: int, adding: int, limit: int) -> None:
    """Recusa a mudança se a pessoa passaria do limite (conta pelo pior caso)."""
    if current + adding > limit:
        raise AccountLimitError(
            f"Limite de {limit:,} itens por conta (somando as carteiras) atingido.".replace(
                ",", "."
            )
        )


def _fits(value: Decimal, places: Decimal) -> bool:
    return value == value.quantize(places)


def check_trade_ranges(trades: Iterable[Trade]) -> None:
    for trade in trades:
        if (
            trade.quantity >= _MAX_QUANTITY
            or trade.unit_price.amount >= _MAX_UNIT_PRICE
            or trade.fees.amount >= _MAX_MONEY
        ):
            raise ValueOutOfRangeError("Valores fora do intervalo aceito.")
        if not (
            _fits(trade.quantity, _QUANTITY_PLACES)
            and _fits(trade.unit_price.amount, _PRICE_PLACES)
            and _fits(trade.fees.amount, _CENT)
        ):
            raise ValueOutOfRangeError(
                "Casas decimais demais (quantidade até 10, preço até 8, custos até 2)."
            )


def check_income_ranges(events: Iterable[IncomeEvent]) -> None:
    for event in events:
        if (
            event.amount.amount >= _MAX_MONEY
            or (event.quantity is not None and event.quantity >= _MAX_QUANTITY)
            or (event.gross is not None and event.gross.amount >= _MAX_MONEY)
        ):
            raise ValueOutOfRangeError("Valores fora do intervalo aceito.")
        if not _fits(event.amount.amount, _CENT):
            raise ValueOutOfRangeError("Valores de proventos devem ter até 2 casas decimais.")


def check_typed_income(
    per_share: Decimal | None, quantity: Decimal | None, amount: Decimal | None
) -> None:
    """O que a pessoa digita num provento cabe nas colunas sem arredondar em silêncio
    (na tela, quem confere é o formulário da API)."""
    if per_share is not None and (
        per_share >= _MAX_PER_SHARE or not _fits(per_share, _QUANTITY_PLACES)
    ):
        raise ValueOutOfRangeError("Valor por cota fora do intervalo aceito (até 10 casas).")
    if quantity is not None and (
        quantity >= _MAX_QUANTITY or not _fits(quantity, _QUANTITY_PLACES)
    ):
        raise ValueOutOfRangeError("Quantidade fora do intervalo aceito (até 10 casas).")
    if amount is not None and (amount >= _MAX_MONEY or not _fits(amount, _CENT)):
        raise ValueOutOfRangeError("Valores de proventos devem ter até 2 casas decimais.")


def check_event_ranges(events: Iterable[CorporateEvent]) -> None:
    for event in events:
        cost = event.unit_cost.amount if event.unit_cost is not None else Decimal(0)
        if event.quantity >= _MAX_QUANTITY or cost >= _MAX_UNIT_PRICE:
            raise ValueOutOfRangeError("Valores fora do intervalo aceito.")
        if not (_fits(event.quantity, _QUANTITY_PLACES) and _fits(cost, _PRICE_PLACES)):
            raise ValueOutOfRangeError("Casas decimais demais (quantidade até 10, custo até 8).")


def check_rights_ranges(moves: Iterable[RightsMove]) -> None:
    for move in moves:
        if move.unit_price is not None and move.unit_price.amount <= 0:
            raise ValueOutOfRangeError("Valores fora do intervalo aceito.")
        price = move.unit_price.amount if move.unit_price is not None else Decimal(0)
        if move.quantity >= _MAX_QUANTITY or price >= _MAX_UNIT_PRICE:
            raise ValueOutOfRangeError("Valores fora do intervalo aceito.")
        if not (_fits(move.quantity, _QUANTITY_PLACES) and _fits(price, _PRICE_PLACES)):
            raise ValueOutOfRangeError("Casas decimais demais (quantidade até 10, preço até 8).")


def check_entry_ranges(entries: Iterable[HoldingEntry]) -> None:
    for entry in entries:
        if entry.amount.amount >= _MAX_MONEY:
            raise ValueOutOfRangeError("Valores fora do intervalo aceito.")
        if not _fits(entry.amount.amount, _CENT):
            raise ValueOutOfRangeError("Use até 2 casas decimais.")
