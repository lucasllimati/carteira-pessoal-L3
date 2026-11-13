"""Posição e preço médio derivados do ledger.

Regras:
- Compra soma quantidade e custo (preço x quantidade + custos da operação).
- Venda não altera o preço médio: baixa o custo proporcional e registra o resultado
  realizado (valor líquido da venda - custo baixado). Vender tudo baixa o custo exato.
- Desdobramento/grupamento: quantidade x to / from (proporção inteira, exata quando
  divisível); custo total mantido.
- Ordem: por data; na mesma data, eventos corporativos (data-ex) antes das
  negociações. Compra e venda do mesmo ticker no mesmo dia (day trade) são
  recusadas: o resultado dependeria da ordem de importação, e a B3 não informa a
  sequência intradiária. Vendas no mesmo dia podem vir em qualquer ordem.
- Posição zerada sai das posições abertas. Venda a descoberto não é suportada.
- Contas no contexto DOMAIN_DECIMAL_CONTEXT (34 dígitos significativos).
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
from types import MappingProxyType
from typing import assert_never

from carteira.domain.errors import (
    CurrencyMismatchError,
    InsufficientPositionError,
    InvalidTransactionError,
    UnsupportedOperationError,
)
from carteira.domain.ledger import LedgerEntry, Split, Trade, TradeSide
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Money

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
        """Custo total / quantidade (34 dígitos; arredondar só na exibição)."""
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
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
    positions: Mapping[str, Position] = field(hash=False)
    realized: tuple[SaleResult, ...]

    def __post_init__(self) -> None:
        # Cópia somente leitura: quem chamou não consegue alterar o estado depois.
        object.__setattr__(self, "positions", MappingProxyType(dict(self.positions)))
        object.__setattr__(self, "realized", tuple(self.realized))


def build_portfolio(entries: Iterable[LedgerEntry]) -> PortfolioState:
    ordered = sorted(enumerate(entries), key=_processing_order)
    _reject_same_day_buy_and_sell(entry for _, entry in ordered)
    positions: dict[str, Position] = {}
    realized: list[SaleResult] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for _, entry in ordered:
            if isinstance(entry, Split):
                _apply_split(positions, entry)
                continue
            match entry.side:
                case TradeSide.BUY:
                    _apply_buy(positions, entry)
                case TradeSide.SELL:
                    realized.append(_apply_sell(positions, entry))
                case _:  # pragma: no cover - checagem de exaustividade (mypy)
                    assert_never(entry.side)
    return PortfolioState(positions=positions, realized=tuple(realized))


def _processing_order(item: tuple[int, LedgerEntry]) -> tuple[date, int, int]:
    index, entry = item
    if isinstance(entry, Split):
        return (entry.ex_date, _CORPORATE_ACTIONS_FIRST, index)
    return (entry.trade_date, _TRADES_AFTER, index)


def _reject_same_day_buy_and_sell(entries: Iterable[LedgerEntry]) -> None:
    sides: defaultdict[tuple[date, str], set[TradeSide]] = defaultdict(set)
    for entry in entries:
        if isinstance(entry, Trade):
            key = (entry.trade_date, entry.ticker)
            sides[key].add(entry.side)
            if len(sides[key]) > 1:
                raise UnsupportedOperationError(
                    f"Compra e venda de {entry.ticker} no mesmo dia (day trade) "
                    "ainda não são suportadas.",
                    ticker=entry.ticker,
                    trade_date=entry.trade_date,
                )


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
        raise InsufficientPositionError(trade.ticker, requested=trade.quantity, held=held)
    if trade.unit_price.currency != current.total_cost.currency:
        raise CurrencyMismatchError(
            f"Venda de {trade.ticker} em moeda diferente da posição em carteira."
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
    # Multiplica antes de dividir: exato sempre que a quantidade for divisível.
    quantity = current.quantity * split.to_quantity / split.from_quantity
    positions[split.ticker] = Position(split.ticker, quantity, current.total_cost)
