"""Marcação na curva da renda fixa e preços do Tesouro (ADR 0020).

Estimativa **bruta, antes do IR**: o domínio não calcula imposto de renda fixa (a regra
regressiva depende de regra fiscal documentada, ainda não feita).

- Indexador (`Indexer`): prefixado (% a.a.), % do CDI, IPCA + taxa real (% a.a.) ou
  Selic + taxa (% a.a.).
- Convenção de 252 dias úteis por ano (a do mercado brasileiro). Dia útil = dia de
  semana fora dos feriados nacionais e dias sem expediente bancário
  (`tax.business_days`); é uma aproximação do calendário da ANBIMA.
- Premissas (`Assumptions`): CDI anual = a média diária recente anualizada; IPCA anual
  = o IPCA acumulado dos últimos 12 meses publicados. São mostradas na tela.
- % do CDI: o dia rende `pct x CDI do dia`. Nos dias já passados vale o CDI publicado
  (quando guardado); nos demais, a premissa.
- Selic + taxa: `(1 + Selic do dia) x (1 + taxa)^(1/252)`, com a Selic diária publicada
  nos dias passados e a premissa (a média recente anualizada) nos demais.
- IPCA + taxa: `(1 + IPCA) x (1 + taxa)` ao ano, pela premissa em todo o período.
- Cada fluxo (o último saldo, aportes e resgates depois dele) é levado à data pedida
  a partir do próprio dia; o valor nunca fica negativo.
"""

from bisect import bisect_left
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum
from functools import cache
from typing import Protocol

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.tax.business_days import holidays

YEAR_BUSINESS_DAYS = 252
_HUNDRED = Decimal(100)
_CENTS = Decimal("0.01")
_RATE_PLACES = 4
_SATURDAY = 5


class IndexKind(StrEnum):
    PREFIXED = "prefixed"  # % ao ano
    CDI = "cdi"  # % do CDI
    IPCA = "ipca"  # IPCA + % ao ano
    SELIC = "selic"  # Selic + % ao ano


# Têm taxa publicada dia a dia pelo Banco Central.
DAILY_KINDS = frozenset({IndexKind.CDI, IndexKind.SELIC})

# Faixas aceitas (inclusive no topo). Fora disso é erro de digitação.
_RATE_RANGE: dict[IndexKind, tuple[Decimal, Decimal, bool]] = {
    # (mínimo, máximo, aceita o mínimo)
    IndexKind.PREFIXED: (Decimal(0), Decimal(100), False),
    IndexKind.CDI: (Decimal(0), Decimal(300), False),
    IndexKind.IPCA: (Decimal(0), Decimal(30), True),
    IndexKind.SELIC: (Decimal(0), Decimal(10), True),
}


@dataclass(frozen=True, slots=True)
class Indexer:
    kind: IndexKind
    rate: Decimal

    def __post_init__(self) -> None:
        try:
            object.__setattr__(self, "kind", IndexKind(self.kind))
        except ValueError:
            raise InvalidTransactionError("Indexador desconhecido.") from None
        rate = self.rate
        if not isinstance(rate, Decimal) or not rate.is_finite():
            raise InvalidTransactionError("Taxa do indexador inválida.")
        exponent = rate.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -_RATE_PLACES:
            raise InvalidTransactionError(f"Taxa do indexador: até {_RATE_PLACES} casas.")
        low, high, closed = _RATE_RANGE[self.kind]
        if rate > high or rate < low or (rate == low and not closed):
            raise InvalidTransactionError("Taxa do indexador fora da faixa aceita.")


@dataclass(frozen=True, slots=True)
class Assumptions:
    """Premissas anuais (%) usadas no futuro; `None` = sem dado."""

    cdi_annual_pct: Decimal | None
    ipca_annual_pct: Decimal | None
    selic_annual_pct: Decimal | None = None


def annualized_daily_pct(daily: Sequence[Decimal]) -> Decimal | None:
    """Média das taxas diárias (% ao dia) levada a 252 dias úteis (% ao ano)."""
    if not daily:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        mean = sum(daily, Decimal(0)) / len(daily)
        return ((1 + mean / _HUNDRED) ** YEAR_BUSINESS_DAYS - 1) * _HUNDRED


def accumulated_pct(monthly: Iterable[Decimal]) -> Decimal | None:
    """Taxas mensais (%) encadeadas: (1 + a)(1 + b)... - 1, em %."""
    factor: Decimal | None = None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for rate in monthly:
            factor = (factor if factor is not None else Decimal(1)) * (1 + rate / _HUNDRED)
        return None if factor is None else (factor - 1) * _HUNDRED


@cache
def _holidays(year: int) -> frozenset[date]:
    return holidays(year)


def _weekdays(start: date, end: date) -> int:
    days = (end - start).days
    if days <= 0:
        return 0
    weeks, rest = divmod(days, 7)
    first = start.weekday()
    return weeks * 5 + sum(1 for i in range(rest) if (first + i) % 7 < _SATURDAY)


def business_days(start: date, end: date) -> int:
    """Dias úteis d com start <= d < end."""
    if end <= start:
        return 0
    count = _weekdays(start, end)
    for year in range(start.year, end.year + 1):
        count -= sum(
            1 for day in _holidays(year) if start <= day < end and day.weekday() < _SATURDAY
        )
    return count


def _daily_factor(indexer: Indexer, assumptions: Assumptions) -> Decimal | None:
    """Fator de um dia útil pela premissa."""
    rate = indexer.rate / _HUNDRED
    one_day = Decimal(1) / YEAR_BUSINESS_DAYS
    if indexer.kind is IndexKind.PREFIXED:
        return (1 + rate) ** one_day
    if indexer.kind in {IndexKind.IPCA, IndexKind.SELIC}:
        ipca = indexer.kind is IndexKind.IPCA
        base = assumptions.ipca_annual_pct if ipca else assumptions.selic_annual_pct
        return None if base is None else ((1 + base / _HUNDRED) * (1 + rate)) ** one_day
    if assumptions.cdi_annual_pct is None:
        return None
    cdi_day = (1 + assumptions.cdi_annual_pct / _HUNDRED) ** one_day - 1
    return 1 + cdi_day * rate


def _published_day(indexer: Indexer) -> Callable[[Decimal], Decimal]:
    """Fator de um dia passado, da taxa publicada (% ao dia) do CDI ou da Selic."""
    rate = indexer.rate / _HUNDRED
    if indexer.kind is IndexKind.SELIC:
        spread = (1 + rate) ** (Decimal(1) / YEAR_BUSINESS_DAYS)
        return lambda day: (1 + day / _HUNDRED) * spread
    return lambda day: 1 + day / _HUNDRED * rate


class _Published:
    """Taxas publicadas antes de hoje, como produto acumulado: o fator de qualquer trecho
    sai por busca binária (custo por fluxo O(log n), não O(n))."""

    def __init__(self, published: Mapping[date, Decimal], today: date, indexer: Indexer) -> None:
        factor = _published_day(indexer)
        self.days = sorted(day for day in published if day < today)
        self.cumulative = [Decimal(1)]
        for day in self.days:
            self.cumulative.append(self.cumulative[-1] * factor(published[day]))

    def between(self, start: date, end: date) -> tuple[Decimal, int]:
        """Fator e número de dias publicados com start <= d < end."""
        low, high = bisect_left(self.days, start), bisect_left(self.days, end)
        if high <= low:
            return Decimal(1), 0
        return self.cumulative[high] / self.cumulative[low], high - low


def _segment(  # noqa: PLR0917 - trecho, indexador e as duas fontes de taxa
    start: date,
    end: date,
    indexer: Indexer,
    premise: Decimal,
    today: date,
    published: _Published | None,
) -> Decimal:
    """Fator acumulado de start (inclusive) a end (exclusive)."""
    if end <= start:
        return Decimal(1)
    if published is None:
        return premise ** business_days(start, end)
    past_end = min(end, today)
    factor, used = published.between(start, past_end)
    missing = max(business_days(start, past_end) - used, 0) if past_end > start else 0
    future = business_days(max(start, today), end)
    return factor * premise ** (missing + future)


def project(  # noqa: PLR0917 - fluxos, data, indexador, premissas e a taxa publicada
    flows: Sequence[tuple[date, Decimal]],
    until: date,
    indexer: Indexer,
    assumptions: Assumptions,
    today: date,
    published_daily: Mapping[date, Decimal] | None = None,
    currency: Currency = Currency.BRL,
) -> Money | None:
    """Valor estimado (bruto) em `until`; `None` sem fluxos, antes do início ou sem premissa.

    `published_daily` é a série do indexador (CDI ou Selic); nos outros tipos não é usada."""
    if not flows or until < max(day for day, _ in flows):
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        premise = _daily_factor(indexer, assumptions)
        if premise is None:
            return None
        published = (
            _Published(published_daily, today, indexer)
            if published_daily and indexer.kind in DAILY_KINDS
            else None
        )
        total = Decimal(0)
        for day, amount in flows:
            total += amount * _segment(day, until, indexer, premise, today, published)
        total = max(total, Decimal(0))
        return Money(total.quantize(_CENTS, rounding=ROUND_HALF_EVEN), currency)


def effective_annual_pct(indexer: Indexer, assumptions: Assumptions) -> Decimal | None:
    """Taxa anual equivalente pela premissa (para mostrar ao lado da projeção)."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        premise = _daily_factor(indexer, assumptions)
        return None if premise is None else (premise**YEAR_BUSINESS_DAYS - 1) * _HUNDRED


# --- Tesouro Direto (preços públicos do Tesouro Transparente) ----------------------------


class TreasuryBond(StrEnum):
    SELIC = "selic"
    PREFIXED = "prefixado"
    PREFIXED_COUPON = "prefixado_juros"
    IPCA = "ipca"
    IPCA_COUPON = "ipca_juros"
    IGPM_COUPON = "igpm_juros"
    RENDA_MAIS = "renda_mais"
    EDUCA_MAIS = "educa_mais"


TREASURY_LABEL: dict[TreasuryBond, str] = {
    TreasuryBond.SELIC: "Tesouro Selic",
    TreasuryBond.PREFIXED: "Tesouro Prefixado",
    TreasuryBond.PREFIXED_COUPON: "Tesouro Prefixado com Juros Semestrais",
    TreasuryBond.IPCA: "Tesouro IPCA+",
    TreasuryBond.IPCA_COUPON: "Tesouro IPCA+ com Juros Semestrais",
    TreasuryBond.IGPM_COUPON: "Tesouro IGP-M com Juros Semestrais",
    TreasuryBond.RENDA_MAIS: "Tesouro Renda+ Aposentadoria Extra",
    TreasuryBond.EDUCA_MAIS: "Tesouro Educa+",
}
_BY_LABEL = {label.casefold(): bond for bond, label in TREASURY_LABEL.items()}


def treasury_bond_from_label(label: str) -> TreasuryBond | None:
    """Tipo do título pelo nome do arquivo público; desconhecido = `None`."""
    return _BY_LABEL.get(" ".join(label.split()).casefold())


@dataclass(frozen=True, slots=True)
class TreasuryPrice:
    """Preço de um título num dia: PU de resgate (venda pelo investidor) e a taxa."""

    bond: TreasuryBond
    maturity: date
    base_date: date
    redemption_price: Decimal  # R$ por título
    redemption_rate: Decimal | None  # % a.a.

    def __post_init__(self) -> None:
        price = self.redemption_price
        if not isinstance(price, Decimal) or not price.is_finite() or price <= 0:
            raise InvalidTransactionError("Preço do título inválido.")


type TreasuryKey = tuple[TreasuryBond, date]


def treasury_value(price: TreasuryPrice, quantity: Decimal) -> Money:
    """Valor de hoje = PU de resgate x quantidade, em centavos (HALF_EVEN)."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        amount = (price.redemption_price * quantity).quantize(_CENTS, rounding=ROUND_HALF_EVEN)
    return Money(amount, Currency.BRL)


class TreasuryPriceProvider(Protocol):
    """Preços do dia mais recente publicado, por título; vazio quando não deu para buscar."""

    def prices(self) -> Mapping[TreasuryKey, TreasuryPrice]: ...
