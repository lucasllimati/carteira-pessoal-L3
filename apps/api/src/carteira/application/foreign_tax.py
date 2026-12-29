"""Apuração anual do exterior (Lei 14.754/2023) a partir do ledger da carteira principal.

Entram as ações, ETFs e REITs negociados em dólar e os proventos deles já recebidos
(o estimado não entra, como no IRPF: caso irpf-005). Cripto, renda fixa, caixa e outros
em dólar ficam de fora, com o motivo. A PTAX vem do Banco Central (ADR 0016): só o código
da série e as datas saem.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    IncomeRepository,
    LedgerRepository,
    TaxRepository,
)
from carteira.application.imports import load_portfolio
from carteira.application.tax import CostGap, cost_gaps, load_tax_data
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Split, Trade, TradeSide
from carteira.domain.market import UsdBuyRateProvider, UsdRateProvider
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.position import replay
from carteira.domain.tax.foreign import (
    FIRST_YEAR,
    FOREIGN_RATE,
    RATE_LOOKBACK_DAYS,
    DollarCost,
    ForeignHolding,
    ForeignPayment,
    ForeignYear,
    MissingRateError,
    Rates,
    dollar_costs,
    foreign_holdings,
    foreign_year,
)
from carteira.domain.tax.rules import in_force

FOREIGN_CLASSES = frozenset({AssetClass.STOCKS, AssetClass.ETFS_EXTERIOR, AssetClass.REITS})
OUTSIDE_REASON = (
    "Fora desta apuração: só ações, ETFs e REITs do exterior entram aqui. Cripto, renda fixa "
    "e conta em dólar têm regras próprias; confira com um contador."
)
ESTIMATED_REASON = (
    "Provento estimado (Yahoo): não entra na conta. Lance o valor recebido, com o bruto e o "
    "imposto retido, para ele contar."
)
RATES_OFF = "A cotação do dólar está desligada neste servidor (BENCHMARKS_ENABLED)."
FUTURE_REASON = (
    "Provento com pagamento depois de hoje: entra quando for recebido (regime de caixa)."
)
# A busca da PTAX começa num bloco fixo de 5 anos (1º/1 de 2020, 2025...): todo mundo pede
# os mesmos intervalos (o cache serve a todos) e a data da primeira operação não sai.
_GRID_YEARS = 5
_FIRST_PTAX_YEAR = 1985  # a série 1 do SGS começa no fim de 1984


@dataclass(frozen=True, slots=True)
class Skipped:
    ticker: str
    reason: str


@dataclass(frozen=True, slots=True)
class ForeignReport:
    year: int
    years: list[int]
    computed: ForeignYear | None
    unavailable: str | None  # por que o ano não foi apurado (sem PTAX)
    skipped: list[Skipped] = field(default_factory=list)
    # posição em 31/12 do ano anterior e do ano, para Bens e Direitos (caso exterior-002)
    holdings: tuple[ForeignHolding, ...] = ()
    classes: dict[str, AssetClass] = field(default_factory=dict)
    # Vendas com o custo incompleto que mexem neste ano (caso custos-002).
    gaps: list[CostGap] = field(default_factory=list)
    # Há compra e venda do mesmo ativo no mesmo dia até o ano (caso exterior-003, dúvida 33).
    same_day: bool = False


def rate_pct(year: int) -> Decimal:
    """Alíquota do ano em %, da regra versionada (15% desde 2024)."""
    return in_force(FOREIGN_RATE, date(year, 12, 31)) * 100


def _day(entry: LedgerEntry) -> date:
    if isinstance(entry, Trade):
        return entry.trade_date
    if isinstance(entry, Split):
        return entry.ex_date
    return entry.event_date


def _currency(entry: LedgerEntry) -> Currency | None:
    if isinstance(entry, Trade):
        return entry.unit_price.currency
    if isinstance(entry, CorporateEvent):
        return entry.currency
    return None


def foreign_cost_gaps(entries: Sequence[LedgerEntry], year: int) -> list[CostGap]:
    """Vendas com o custo incompleto que mexem na apuração de `year`: as do ano e, desde
    2024, as de antes (a perda que segue). Das seguintes, só as que passaram do que havia:
    a compra que falta pode ser de antes de 31/12, e a posição do ano está menor."""
    sales = [step.sale for step in replay(entries, abroad=True) if step.sale is not None]
    return [
        gap
        for gap in cost_gaps(sales)
        if gap.day.year >= FIRST_YEAR and (gap.day.year <= year or gap.shortfall)
    ]


def sold_on_a_day_it_bought(entries: Sequence[LedgerEntry], year: int) -> bool:
    """Algum ativo tem compra e venda no mesmo dia até o fim de `year`? A ordem dentro do
    dia define o custo que chega às vendas seguintes, mesmo quando o dia é antigo."""
    sides: defaultdict[tuple[date, str], set[TradeSide]] = defaultdict(set)
    for entry in entries:
        if isinstance(entry, Trade) and entry.trade_date.year <= year:
            sides[(entry.trade_date, entry.ticker)].add(entry.side)
    return any(len(found) > 1 for found in sides.values())


def _years(days: Sequence[date], today: date) -> list[int]:
    first = max(FIRST_YEAR, min((d.year for d in days), default=today.year))
    return list(range(today.year, first - 1, -1))


def _rates(
    days: Sequence[date],
    *,
    need_buy: bool,
    end: date,
    sell: UsdRateProvider,
    buy: UsdBuyRateProvider | None,
) -> Rates:
    if not days:
        return Rates(sell={}, buy={})
    first = (min(days) - timedelta(days=RATE_LOOKBACK_DAYS)).year
    start = date(max(_FIRST_PTAX_YEAR, first - first % _GRID_YEARS), 1, 1)
    bought = buy.usd_buy(start, end) if need_buy and buy is not None else {}
    return Rates(sell=sell.usd_sell(start, end), buy=bought)


def sell_rates(
    days: Sequence[date], end: date, sell: UsdRateProvider | None
) -> Mapping[date, Decimal]:
    """PTAX de venda do primeiro dia até `end`; vazio com o Banco Central desligado."""
    return {} if sell is None else _rates(days, need_buy=False, end=end, sell=sell, buy=None).sell


def foreign_tax_report(  # noqa: PLR0917 - repositórios e as duas cotações
    ledger: LedgerRepository,
    assets: AssetRepository,
    income: IncomeRepository,
    tax: TaxRepository,
    user_id: uuid.UUID,
    year: int,
    today: date,
    sell: UsdRateProvider | None,
    buy: UsdBuyRateProvider | None,
) -> ForeignReport:
    rows = [row for row in income.list_rows(user_id) if row.currency == Currency.USD.value]
    data = load_tax_data(
        ledger, assets, tax, user_id, extra=((row.ticker, Currency.USD) for row in rows)
    )
    in_usd = {entry.ticker for entry in data.entries if _currency(entry) is Currency.USD} | {
        row.ticker for row in rows
    }
    mine = {t for t in in_usd if data.classes.get(t) in FOREIGN_CLASSES}
    skipped = [Skipped(t, OUTSIDE_REASON) for t in sorted(in_usd - mine)]
    entries = [
        e
        for e in data.entries
        if e.ticker in mine and (isinstance(e, Split) or _currency(e) is Currency.USD)
    ]
    payments: list[ForeignPayment] = []
    for row in rows:
        if row.ticker not in mine or not FIRST_YEAR <= row.pay_date.year <= year:
            continue
        reason = (
            ESTIMATED_REASON
            if row.origin == "auto"
            else FUTURE_REASON
            if row.pay_date > today
            else None
        )
        if reason is not None:
            if Skipped(row.ticker, reason) not in skipped:
                skipped.append(Skipped(row.ticker, reason))
            continue
        gross = None if row.gross_amount is None else Money(row.gross_amount, Currency.USD)
        payments.append(
            ForeignPayment(
                row.pay_date, row.ticker, row.kind, Money(row.amount, Currency.USD), gross
            )
        )
    gaps = foreign_cost_gaps(entries, year)
    days = [_day(e) for e in entries] + [p.pay_date for p in payments]
    years = _years(days, today)
    need_buy = any(p.gross is not None and p.gross.amount > p.received.amount for p in payments)
    if (sell is None and days) or (need_buy and buy is None):
        return ForeignReport(year, years, None, RATES_OFF, skipped, gaps=gaps)
    end = min(date(year, 12, 31), today)
    rates = (
        _rates(days, need_buy=need_buy, end=end, sell=sell, buy=buy)
        if sell is not None
        else Rates({}, {})
    )
    try:
        computed = foreign_year(entries, payments, rates, year)
        holdings = foreign_holdings(entries, rates, year)
    except MissingRateError as error:
        return ForeignReport(year, years, None, str(error), skipped, gaps=gaps)
    short = {gap.ticker for gap in gaps if gap.shortfall and gap.day.year >= year}
    return ForeignReport(
        year,
        years,
        computed,
        None,
        skipped,
        tuple(replace(h, cost_pending=True) if h.ticker in short else h for h in holdings),
        {h.ticker: data.classes[h.ticker] for h in holdings},
        gaps,
        sold_on_a_day_it_bought(entries, year),
    )


def costs_in_dollar(
    ledger: LedgerRepository, user_id: uuid.UUID, sell: UsdRateProvider, today: date
) -> tuple[DollarCost, ...]:
    """O custo em dólar e em reais de tudo o que a carteira em uso tem em dólar."""
    entries = load_portfolio(ledger, user_id).entries
    abroad = {entry.ticker for entry in entries if _currency(entry) is Currency.USD}
    mine = [entry for entry in entries if entry.ticker in abroad]
    rates = _rates([_day(e) for e in mine], need_buy=False, end=today, sell=sell, buy=None)
    return dollar_costs(mine, rates.sell, today)
