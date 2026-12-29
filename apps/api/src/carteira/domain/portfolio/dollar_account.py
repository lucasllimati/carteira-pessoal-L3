"""A conta em dólar: conversões de reais, o saldo que elas enchem e o resultado de verdade.

- O dinheiro convertido enche um saldo; as compras gastam dele e as vendas e os proventos
  voltam para ele. Nenhuma compra é presa a uma conversão.
- `brl` é tudo o que saiu do banco (com IOF e taxa) ou, na volta, o que chegou nele. O que a
  conversão custou é a diferença para o dólar oficial do dia (PTAX de venda): IOF, taxa e o
  resto, que é o câmbio da corretora.
- O resultado fecha: `total = asset + dollar - costs`. `asset` é o ganho em dólar pelo dólar de
  hoje; `dollar`, o quanto o oficial andou desde cada conversão.
- Nada aqui entra no imposto, que usa a PTAX do dia de cada compra (caso exterior-001).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.ledger import require_business_date
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

_CENT = Decimal("0.01")
_ZERO = Decimal(0)


class ConversionSide(StrEnum):
    BUY = "buy"  # reais viram dólares
    SELL = "sell"  # dólares voltam a ser reais


@dataclass(frozen=True, slots=True)
class Conversion:
    day: date
    side: ConversionSide
    brl: Decimal
    usd: Decimal
    iof: Decimal = _ZERO
    fee: Decimal = _ZERO

    def __post_init__(self) -> None:
        require_business_date(self.day, "Data da conversão")
        if min(self.brl, self.usd) <= 0:
            raise InvalidTransactionError("Os reais e os dólares devem ser maiores que zero.")
        if min(self.iof, self.fee) < 0:
            raise InvalidTransactionError("O IOF e a taxa não podem ser negativos.")
        if self.side is ConversionSide.BUY and self.iof + self.fee >= self.brl:
            raise InvalidTransactionError("O IOF e a taxa não podem passar do que saiu do banco.")

    @property
    def signed_usd(self) -> Decimal:
        return self.usd if self.side is ConversionSide.BUY else -self.usd

    @property
    def signed_brl(self) -> Decimal:
        return self.brl if self.side is ConversionSide.BUY else -self.brl

    @property
    def paid_rate(self) -> Decimal:
        """Reais por dólar, com tudo incluído."""
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return self.brl / self.usd

    def cost(self, official: Decimal) -> Decimal:
        """Quanto a conversão custou a mais que o dólar oficial (negativo: saiu melhor)."""
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return _cents(self.signed_brl - self.signed_usd * official)

    def spread(self, official: Decimal) -> Decimal:
        return self.cost(official) - self.iof - self.fee


@dataclass(frozen=True, slots=True)
class Move:
    """Dinheiro que entrou (positivo) ou saiu num dia."""

    day: date
    amount: Decimal


@dataclass(frozen=True, slots=True)
class Balance:
    usd: Decimal
    missing: Decimal  # quanto o saldo ficou abaixo de zero no pior dia: falta conversão


@dataclass(frozen=True, slots=True)
class Result:
    put_in: Decimal
    worth: Decimal
    total: Decimal
    asset: Decimal
    dollar: Decimal
    costs: Decimal


def _cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_EVEN)


def balance(conversions: Iterable[Conversion], moves: Iterable[Move]) -> Balance:
    """O saldo e o quanto ele já faltou, dia a dia (a ordem dentro do dia não importa)."""
    by_day: dict[date, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for item in conversions:
            by_day[item.day] = by_day.get(item.day, _ZERO) + item.signed_usd
        for move in moves:
            by_day[move.day] = by_day.get(move.day, _ZERO) + move.amount
        held = worst = _ZERO
        for day in sorted(by_day):
            held += by_day[day]
            worst = min(worst, held)
        return Balance(_cents(held), _cents(-worst))


def result(
    conversions: Sequence[tuple[Conversion, Decimal]], worth_usd: Decimal, rate: Decimal
) -> Result:
    """Cada conversão com o oficial do dia dela; `worth_usd` são os ativos e o saldo hoje."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        put_in = sum((c.signed_brl for c, _ in conversions), _ZERO)
        put_usd = sum((c.signed_usd for c, _ in conversions), _ZERO)
        costs = sum((c.cost(official) for c, official in conversions), _ZERO)
        worth = _cents(worth_usd * rate)
        total = worth - put_in
        asset = _cents((worth_usd - put_usd) * rate)
        # O resto, para a soma fechar no centavo.
        return Result(put_in, worth, total, asset, total - asset + costs, costs)
