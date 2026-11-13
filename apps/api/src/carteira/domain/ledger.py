"""Lançamentos canônicos do ledger: a fonte da verdade da carteira.

Posições, preço médio, proventos e IR são sempre derivados destes lançamentos.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Money


class TradeSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


def normalize_ticker(raw: str) -> str:
    ticker = raw.strip().upper()
    if not ticker:
        raise InvalidTransactionError("Ticker não pode ser vazio.")
    return ticker


def _require_positive(value: Decimal, field: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise InvalidTransactionError(f"{field} deve ser um Decimal positivo.")


@dataclass(frozen=True, slots=True)
class Trade:
    """Compra ou venda executada (B3, nota de corretagem, template)."""

    trade_date: date
    ticker: str
    side: TradeSide
    quantity: Decimal
    unit_price: Money
    fees: Money

    def __post_init__(self) -> None:
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        _require_positive(self.quantity, "Quantidade")
        if self.unit_price.amount < 0:
            raise InvalidTransactionError("Preço unitário não pode ser negativo.")
        if self.fees.amount < 0:
            raise InvalidTransactionError("Custos da operação não podem ser negativos.")
        if self.fees.currency != self.unit_price.currency:
            raise InvalidTransactionError("Custos devem estar na mesma moeda do preço.")

    @property
    def gross_value(self) -> Money:
        """Preço unitário x quantidade, sem custos."""
        return self.unit_price * self.quantity


@dataclass(frozen=True, slots=True)
class Split:
    """Desdobramento (ratio > 1) ou grupamento (ratio < 1), com efeito na data-ex.

    Ex.: desdobramento 1:2 → ratio 2; grupamento 10:1 → ratio 0.1.
    """

    ex_date: date
    ticker: str
    ratio: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        _require_positive(self.ratio, "Fator de desdobramento/grupamento")


type LedgerEntry = Trade | Split
