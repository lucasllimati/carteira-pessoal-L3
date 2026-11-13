"""Posição e preço médio derivados do ledger.

Regras:
- Compra soma quantidade e custo (preço x quantidade + custos da operação).
- Venda não altera o preço médio: baixa o custo proporcional e registra o resultado
  realizado (valor líquido da venda - custo baixado). Vender tudo zera o custo exato.
- Desdobramento/grupamento multiplica a quantidade pelo fator e mantém o custo total.
- Ordem: por data; na mesma data, eventos corporativos (data-ex) antes das
  negociações; empates mantêm a ordem de entrada.
- Posição zerada sai das posições abertas. Venda a descoberto não é suportada.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from carteira.domain.errors import (
    CurrencyMismatchError,
    InsufficientPositionError,
    InvalidTransactionError,
)
from carteira.domain.ledger import LedgerEntry, Split, Trade, TradeSide
from carteira.domain.money import Money

_CORPORATE_ACTIONS_FIRST = 0
_TRADES_AFTER = 1


@dataclass(frozen=True, slots=True)
class Position:
    ticker: str
    quantity: Decimal
    total_cost: Money

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise InvalidTransactionError("Posição aberta deve ter quantidade positiva.")

    @property
    def average_cost(self) -> Money:
        """Custo total / quantidade, em precisão cheia (arredondar só na exibição)."""
        return Money(self.total_cost.amount / self.quantity, self.total_cost.currency)


@dataclass(frozen=True, slots=True)
class SaleResult:
    trade_date: date
    ticker: str
    quantity: Decimal
    proceeds: Money
    cost_basis: Money

    @property
    def profit(self) -> Money:
        """Resultado realizado: positivo é lucro, negativo é prejuízo."""
        return self.proceeds - self.cost_basis


@dataclass(frozen=True, slots=True)
class PortfolioState:
    positions: Mapping[str, Position]
    realized: tuple[SaleResult, ...]


def build_portfolio(entries: Iterable[LedgerEntry]) -> PortfolioState:
    positions: dict[str, Position] = {}
    realized: list[SaleResult] = []
    for _, entry in sorted(enumerate(entries), key=_processing_order):
        if isinstance(entry, Split):
            _apply_split(positions, entry)
        elif entry.side is TradeSide.BUY:
            _apply_buy(positions, entry)
        else:
            realized.append(_apply_sell(positions, entry))
    return PortfolioState(positions=MappingProxyType(positions), realized=tuple(realized))


def _processing_order(item: tuple[int, LedgerEntry]) -> tuple[date, int, int]:
    index, entry = item
    if isinstance(entry, Split):
        return (entry.ex_date, _CORPORATE_ACTIONS_FIRST, index)
    return (entry.trade_date, _TRADES_AFTER, index)


def _apply_buy(positions: dict[str, Position], trade: Trade) -> None:
    cost = trade.gross_value + trade.fees
    current = positions.get(trade.ticker)
    if current is None:
        positions[trade.ticker] = Position(trade.ticker, trade.quantity, cost)
        return
    positions[trade.ticker] = Position(
        trade.ticker, current.quantity + trade.quantity, current.total_cost + cost
    )


def _apply_sell(positions: dict[str, Position], trade: Trade) -> SaleResult:
    current = positions.get(trade.ticker)
    if current is None or trade.quantity > current.quantity:
        held = current.quantity if current is not None else Decimal(0)
        raise InsufficientPositionError(
            f"Venda de {trade.quantity} {trade.ticker} maior que a posição em carteira ({held})."
        )
    if trade.unit_price.currency != current.total_cost.currency:
        raise CurrencyMismatchError(
            f"Venda de {trade.ticker} em {trade.unit_price.currency}, "
            f"mas a posição está em {current.total_cost.currency}."
        )
    if trade.quantity == current.quantity:
        cost_basis = current.total_cost
        del positions[trade.ticker]
    else:
        cost_basis = Money(
            current.total_cost.amount * trade.quantity / current.quantity,
            current.total_cost.currency,
        )
        positions[trade.ticker] = Position(
            trade.ticker, current.quantity - trade.quantity, current.total_cost - cost_basis
        )
    return SaleResult(
        trade_date=trade.trade_date,
        ticker=trade.ticker,
        quantity=trade.quantity,
        proceeds=trade.gross_value - trade.fees,
        cost_basis=cost_basis,
    )


def _apply_split(positions: dict[str, Position], split: Split) -> None:
    current = positions.get(split.ticker)
    if current is None:
        return
    positions[split.ticker] = Position(
        split.ticker, current.quantity * split.ratio, current.total_cost
    )
