"""De onde resgatar primeiro (ideia K6; caso rf-003): renda fixa e Tesouro em reais, da menor
para a maior mordida de IR e IOF, e de onde tirar um valor líquido.

- A conta é a do caso rf-001 (`net_estimate`), pelo valor de hoje: preço de resgate do Tesouro,
  curva da taxa combinada ou o último saldo informado, nessa ordem.
- Mordida = (IOF + IR) / valor bruto. Resgate parcial leva a mesma proporção de cada aplicação,
  como em `cost_lots`: o imposto cai na mesma proporção do valor.
- A reserva de emergência vai para o fim da fila, qualquer que seja o imposto.
- `next_drop`: o primeiro dia em que o imposto do mesmo valor cai (30 dias do IOF ou troca de
  faixa do IR) e quanto se deixa de pagar esperando.
- Sem tributação informada, ou sem regra na data, fica de fora da fila e a tela diz. O tributado
  sem saldo informado nem curva também: sem saber o rendimento, "sem imposto" seria engano.
- Não sabe de carência, liquidez, multa nem deságio: a tela pede para conferir antes.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum

from carteira.application.fixed_income import Premises, projection, treasury_quote
from carteira.application.holdings import TAXED_CLASSES, HoldingView, tax_regime_of
from carteira.domain.fixed_income import TreasuryKey, TreasuryPrice
from carteira.domain.holdings import HoldingEntryKind, cost_lots
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency
from carteira.domain.tax.fixed_income import NetEstimate, TaxRegime, net_estimate
from carteira.domain.tax.rules import NoRuleInForceError

_CENT = Decimal("0.01")
_ZERO = Decimal("0.00")
_CHANGES = (30, 181, 361, 721)  # primeiro dia sem IOF e o primeiro de cada faixa do IR


class ValueSource(StrEnum):
    TREASURY = "treasury"
    CURVE = "curve"
    BALANCE = "balance"


@dataclass(frozen=True, slots=True)
class NextDrop:
    day: date
    saving: Decimal


@dataclass(frozen=True, slots=True)
class Candidate:
    id: uuid.UUID
    name: str
    is_emergency_reserve: bool
    maturity_date: date | None
    source: ValueSource
    estimate: NetEstimate
    tax_pct: Decimal  # IOF + IR sobre o valor bruto
    next_drop: NextDrop | None
    take: NetEstimate | None = None  # quanto sair daqui para o valor pedido


class Missing(StrEnum):
    TAX = "tax"  # sem tributação informada, ou sem regra na data
    BALANCE = "balance"  # tributado sem saldo informado nem curva: o rendimento é desconhecido


@dataclass(frozen=True, slots=True)
class Unknown:
    id: uuid.UUID
    name: str
    reason: Missing


@dataclass(frozen=True, slots=True)
class RedeemOrder:
    items: list[Candidate]
    unknown: list[Unknown]
    missing: Decimal  # do valor pedido, o que os investimentos não cobrem


def _value(
    view: HoldingView,
    found: Premises,
    prices: Mapping[TreasuryKey, TreasuryPrice],
    today: date,
) -> tuple[Decimal, ValueSource]:
    if (quote := treasury_quote(view, prices)) is not None:
        return quote.value.amount, ValueSource.TREASURY
    curve = projection(view, found, today)
    if curve is not None and curve.value_today is not None:
        return curve.value_today.amount, ValueSource.CURVE
    return view.summary.current_value.amount, ValueSource.BALANCE


def _next_drop(
    gross: Decimal, lots: Sequence[tuple[date, Decimal]], regime: TaxRegime, today: date
) -> NextDrop | None:
    """O primeiro dia em que o imposto do mesmo valor fica menor que o de hoje."""
    if regime is not TaxRegime.REGRESSIVE:
        return None
    now = net_estimate(gross, lots, regime, today)
    days = {start + timedelta(days=change) for start, _ in lots for change in _CHANGES}
    for day in sorted(day for day in days if day > today):
        saving = net_estimate(gross, lots, regime, day).net - now.net
        if saving > 0:
            return NextDrop(day, saving)
    return None


def _candidate(
    view: HoldingView,
    regime: TaxRegime,
    found: Premises,
    prices: Mapping[TreasuryKey, TreasuryPrice],
    today: date,
) -> Candidate | None:
    lots = cost_lots((e.entry for e in view.entries), view.currency, today)
    gross, source = _value(view, found, prices, today)
    if not lots or gross <= 0:
        return None
    estimate = net_estimate(gross, lots, regime, today)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        pct = (estimate.iof + estimate.income_tax) / gross * 100
    return Candidate(
        id=view.id,
        name=view.name,
        is_emergency_reserve=view.is_emergency_reserve,
        maturity_date=view.maturity_date,
        source=source,
        estimate=estimate,
        tax_pct=pct,
        next_drop=_next_drop(gross, lots, regime, today),
    )


def _part(estimate: NetEstimate, net: Decimal) -> NetEstimate:
    """A parte do investimento que deixa `net` líquido: tudo na mesma proporção."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        share = net / estimate.net

        def cut(value: Decimal) -> Decimal:
            return (value * share).quantize(_CENT, ROUND_HALF_EVEN)

        iof, tax = cut(estimate.iof), cut(estimate.income_tax)
        return NetEstimate(net + iof + tax, cut(estimate.yield_), iof, tax, net)


def redeem_order(
    views: Sequence[HoldingView],
    found: Premises,
    prices: Mapping[TreasuryKey, TreasuryPrice],
    today: date,
    amount: Decimal | None = None,
) -> RedeemOrder:
    items: list[Candidate] = []
    unknown: list[Unknown] = []
    for view in views:
        if (
            view.asset_class not in TAXED_CLASSES
            or view.currency is not Currency.BRL
            or view.summary.closed
        ):
            continue
        regime = tax_regime_of(view)
        try:
            item = None if regime is None else _candidate(view, regime, found, prices, today)
        except (NoRuleInForceError, ArithmeticError):
            regime = item = None
        if regime is None:
            unknown.append(Unknown(view.id, view.name, Missing.TAX))
        elif (
            item is not None
            and regime is TaxRegime.REGRESSIVE
            and item.source is ValueSource.BALANCE
            and not any(e.entry.kind is HoldingEntryKind.BALANCE for e in view.entries)
        ):
            unknown.append(Unknown(view.id, view.name, Missing.BALANCE))
        elif item is not None:
            items.append(item)
    items.sort(key=lambda i: (i.is_emergency_reserve, i.tax_pct, -i.estimate.net, i.name))
    left = amount or _ZERO
    for index, item in enumerate(items):
        if left <= 0:
            break
        net = min(left, item.estimate.net)
        if net <= 0:
            continue
        items[index] = replace(
            item, take=item.estimate if net == item.estimate.net else _part(item.estimate, net)
        )
        left -= net
    return RedeemOrder(items, unknown, left)
