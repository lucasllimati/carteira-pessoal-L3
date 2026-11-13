"""Lançamentos canônicos do ledger: a fonte da verdade da carteira.

Posições, preço médio, proventos e IR são sempre derivados destes lançamentos.
"""

from dataclasses import dataclass
from datetime import date, datetime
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


def _require_business_date(value: object, field: str) -> None:
    # datetime é subclasse de date; aceitar misturaria instantes com datas de negócio.
    if isinstance(value, datetime) or not isinstance(value, date):
        raise InvalidTransactionError(f"{field} deve ser uma data, sem horário.")


def _require_positive_decimal(value: object, field: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise InvalidTransactionError(f"{field} deve ser um Decimal positivo.")


def _require_positive_int(value: object, field: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise InvalidTransactionError(f"{field} deve ser um inteiro positivo.")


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
        _require_business_date(self.trade_date, "Data da negociação")
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        try:
            # Valores vindos de banco/JSON chegam como str; normaliza para o enum.
            object.__setattr__(self, "side", TradeSide(self.side))
        except ValueError:
            raise InvalidTransactionError("Tipo de negociação desconhecido.") from None
        _require_positive_decimal(self.quantity, "Quantidade")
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
    """Desdobramento ou grupamento, com efeito na data-ex.

    Guardado como proporção inteira para ser exato: cada `from_quantity` ações viram
    `to_quantity`. Desdobramento 1:2 → (1, 2); grupamento 3:1 → (3, 1).
    """

    ex_date: date
    ticker: str
    from_quantity: int
    to_quantity: int

    def __post_init__(self) -> None:
        _require_business_date(self.ex_date, "Data-ex")
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        _require_positive_int(self.from_quantity, "Quantidade de origem")
        _require_positive_int(self.to_quantity, "Quantidade de destino")
        if self.from_quantity == self.to_quantity:
            raise InvalidTransactionError("Desdobramento/grupamento com proporção 1:1.")


type LedgerEntry = Trade | Split
