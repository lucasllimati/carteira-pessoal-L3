"""Análise de proventos com filtros: totais, média mensal do período e agrupamentos."""

from datetime import date
from decimal import Decimal, localcontext

import pytest

from carteira.application import income_analysis
from carteira.application.income_analysis import (
    IncomeFilters,
    InvalidPeriodError,
    analyze_income,
    default_period,
    resolve_sectors,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.classes import AssetClass

BRL = Currency.BRL
CLASSES = {"ITSA4": AssetClass.ACOES, "HGLG11": AssetClass.FIIS, "VOO": AssetClass.ETFS_EXTERIOR}


def event(
    day: str, ticker: str, kind: IncomeKind, amount: str, currency: Currency = BRL
) -> IncomeEvent:
    return IncomeEvent(date.fromisoformat(day), ticker, kind, Money(Decimal(amount), currency))


EVENTS = [
    event("2026-01-15", "ITSA4", IncomeKind.DIVIDEND, "10.00"),
    event("2026-01-14", "HGLG11", IncomeKind.FII_INCOME, "30.00"),
    event("2026-02-13", "HGLG11", IncomeKind.FII_INCOME, "30.00"),
    event("2026-03-16", "ITSA4", IncomeKind.JCP, "20.00"),
    event("2025-12-15", "ITSA4", IncomeKind.DIVIDEND, "99.00"),  # fora do período
    event("2026-02-17", "VOO", IncomeKind.DIVIDEND, "1.50", Currency.USD),
]


def period(start: str = "2026-01", end: str = "2026-03", **extra: frozenset[str]) -> IncomeFilters:
    return IncomeFilters(YearMonth.parse(start), YearMonth.parse(end), **extra)


def test_totals_and_monthly_average_cover_the_whole_period() -> None:
    result = analyze_income(EVENTS, CLASSES, period())

    brl = result.totals[BRL]
    assert result.months_count == 3
    assert brl.total == Money(Decimal("90.00"), BRL)
    assert brl.monthly_average == Money(Decimal("30.00"), BRL)  # 90 / 3 meses
    assert result.totals[Currency.USD].monthly_average == Money(Decimal("0.50"), Currency.USD)


def test_months_without_income_appear_with_zero() -> None:
    result = analyze_income(EVENTS, CLASSES, period("2026-01", "2026-04"))

    brl = [(str(m.month), m.amount.amount) for m in result.by_month if m.currency == BRL]
    assert brl == [
        ("2026-01", Decimal("40.00")),
        ("2026-02", Decimal("30.00")),
        ("2026-03", Decimal("20.00")),
        ("2026-04", Decimal("0")),
    ]


def test_groups_by_kind_class_and_ticker_with_share_and_average() -> None:
    result = analyze_income(EVENTS, CLASSES, period())

    by_class = {(g.key, g.currency): g for g in result.by_class}
    fii = by_class[("fiis", BRL)]
    assert fii.total == Money(Decimal("60.00"), BRL)
    assert fii.monthly_average == Money(Decimal("20.00"), BRL)
    assert round(fii.share, 10) == Decimal("0.6666666667")
    assert fii.months_paid == 2
    by_ticker = [(g.key, g.total.amount) for g in result.by_ticker if g.currency == BRL]
    assert by_ticker == [("HGLG11", Decimal("60.00")), ("ITSA4", Decimal("30.00"))]
    kinds = {g.key: g.total.amount for g in result.by_kind if g.currency == BRL}
    assert kinds == {
        "rendimento": Decimal("60.00"),
        "dividendo": Decimal("10.00"),
        "jcp": Decimal("20.00"),
    }


def test_filters_by_kind_class_and_ticker() -> None:
    only_jcp = analyze_income(EVENTS, CLASSES, period(kinds=frozenset({"jcp"})))
    only_fiis = analyze_income(EVENTS, CLASSES, period(classes=frozenset({"fiis"})))
    only_itsa = analyze_income(EVENTS, CLASSES, period(tickers=frozenset({"ITSA4"})))

    assert only_jcp.totals[BRL].total == Money(Decimal("20.00"), BRL)
    assert only_fiis.totals[BRL].total == Money(Decimal("60.00"), BRL)
    assert only_itsa.totals[BRL].total == Money(Decimal("30.00"), BRL)
    assert Currency.USD not in only_itsa.totals


def test_the_choices_list_everything_that_has_income() -> None:
    """Os filtros oferecem o que existe, mesmo fora do período escolhido."""
    result = analyze_income(EVENTS, CLASSES, period(tickers=frozenset({"ITSA4"})))

    assert result.available_tickers == ["HGLG11", "ITSA4", "VOO"]
    assert result.available_classes == ["acoes", "etfs_exterior", "fiis"]
    assert result.available_kinds == ["dividendo", "jcp", "rendimento"]


def test_average_and_share_keep_full_precision() -> None:
    """Arredondar é da borda (API): aqui a média de R$ 10 em 3 meses fica inteira."""
    events = [
        event("2026-01-15", "ITSA4", IncomeKind.DIVIDEND, "10.00"),
        event("2026-01-14", "HGLG11", IncomeKind.FII_INCOME, "20.00"),
    ]

    result = analyze_income(events, CLASSES, period())

    itsa = next(g for g in result.by_ticker if g.key == "ITSA4")
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        assert itsa.monthly_average.amount == Decimal("10.00") / 3
        assert itsa.share == Decimal(1) / 3


def test_shares_are_of_the_total_of_their_own_currency() -> None:
    """Dividendo em BRL e em USD: cada participação é sobre o total da própria moeda."""
    events = [
        event("2026-01-15", "ITSA4", IncomeKind.DIVIDEND, "30.00"),
        event("2026-01-14", "HGLG11", IncomeKind.FII_INCOME, "10.00"),
        event("2026-02-17", "VOO", IncomeKind.DIVIDEND, "2.00", Currency.USD),
    ]

    result = analyze_income(events, CLASSES, period())

    shares = {(g.key, g.currency): g.share for g in result.by_kind}
    assert shares == {
        ("dividendo", BRL): Decimal("0.75"),
        ("rendimento", BRL): Decimal("0.25"),
        ("dividendo", Currency.USD): Decimal(1),
    }


def test_default_period_is_the_last_twelve_months() -> None:
    start, end = default_period(date(2026, 11, 23))

    assert (str(start), str(end)) == ("2025-12", "2026-11")


@pytest.mark.parametrize(
    ("start", "end"),
    [("2026-05", "2026-01"), ("1990-01", "2026-12"), ("1900-01", "9999-12")],
)
def test_invalid_periods_are_refused(start: str, end: str) -> None:
    with pytest.raises(InvalidPeriodError):
        analyze_income(EVENTS, CLASSES, period(start, end))


def test_a_long_period_is_refused_without_listing_its_months(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """1900 a 9999 tem quase 97 mil meses: recusa antes de montar a lista."""

    def boom(*_: object) -> list[YearMonth]:
        raise AssertionError("não devia listar os meses")

    monkeypatch.setattr(income_analysis, "month_range", boom)

    with pytest.raises(InvalidPeriodError, match="30 anos"):
        analyze_income(EVENTS, CLASSES, period("1900-01", "9999-12"))


def rolling(result: income_analysis.IncomeAnalysis, currency: Currency = BRL) -> list:
    return [
        (str(r.month), r.amount.amount, r.months)
        for r in result.rolling_average
        if r.currency == currency
    ]


def test_the_rolling_average_ends_in_each_month_and_counts_only_months_since_the_first() -> None:
    # Dezembro de 2025 (99) fica fora do período, mas entra na média que termina em 2026.
    result = analyze_income(EVENTS, CLASSES, period())

    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        february = Decimal(169) / 3
    assert rolling(result) == [
        ("2026-01", Decimal("69.5"), 2),  # (99 + 40) / 2 meses desde dezembro
        ("2026-02", february, 3),
        ("2026-03", Decimal("47.25"), 4),  # 189 / 4
    ]


def test_the_rolling_average_uses_at_most_the_last_twelve_months() -> None:
    events = [
        event("2025-01-10", "ITSA4", IncomeKind.DIVIDEND, "120.00"),  # 13 meses antes
        event("2026-01-10", "ITSA4", IncomeKind.DIVIDEND, "24.00"),
    ]

    result = analyze_income(events, CLASSES, period("2026-01", "2026-01"))

    assert rolling(result) == [("2026-01", Decimal(2), 12)]  # só 24, em 12 meses


def test_the_rolling_average_follows_the_filters_and_skips_months_before_any_income() -> None:
    result = analyze_income(
        EVENTS, CLASSES, period("2025-11", "2026-03", tickers=frozenset({"HGLG11"}))
    )

    assert rolling(result) == [
        ("2026-01", Decimal(30), 1),
        ("2026-02", Decimal(30), 2),
        ("2026-03", Decimal(20), 3),
    ]


SECTORS = {"ITSA4": "Financeiro", "HGLG11": "Tijolo"}  # VOO sem setor


def test_the_saved_sector_wins_and_a_known_fii_falls_back_to_its_type() -> None:
    classes = {
        "HGLG11": AssetClass.FIIS,
        "MXRF11": AssetClass.FIIS,
        "ZZZZ11": AssetClass.FIIS,
        "ITSA4": AssetClass.ACOES,
    }

    found = resolve_sectors(classes, {"HGLG11": "Galpões", "MXRF11": None})

    assert found == {"HGLG11": "Galpões", "MXRF11": "Papel", "ZZZZ11": "", "ITSA4": ""}


def test_filters_and_groups_by_sector_with_the_unknown_ones_apart() -> None:
    everything = analyze_income(EVENTS, CLASSES, period(), sectors=SECTORS)
    bricks = analyze_income(EVENTS, CLASSES, period(sectors=frozenset({"Tijolo"})), sectors=SECTORS)
    unknown = analyze_income(EVENTS, CLASSES, period(sectors=frozenset({""})), sectors=SECTORS)

    assert [(g.key, g.currency, g.total.amount) for g in everything.by_sector] == [
        ("Tijolo", BRL, Decimal("60.00")),
        ("Financeiro", BRL, Decimal("30.00")),
        ("", Currency.USD, Decimal("1.50")),
    ]
    assert bricks.totals[BRL].total == Money(Decimal("60.00"), BRL)
    assert bricks.available_sectors == ["", "Financeiro", "Tijolo"]  # não some ao filtrar
    assert list(unknown.totals) == [Currency.USD]


@pytest.mark.parametrize("split", ["class", "kind", "sector"])
def test_the_split_of_each_month_adds_up_to_the_month(split: income_analysis.Split) -> None:
    result = analyze_income(EVENTS, CLASSES, period(), sectors=SECTORS, split=split)

    for month in result.by_month:
        parts = [
            p.amount.amount
            for p in result.month_split
            if p.month == month.month and p.amount.currency == month.currency
        ]
        assert sum(parts, Decimal(0)) == month.amount.amount


def test_the_split_respects_the_filters_and_is_empty_when_not_asked() -> None:
    asked = analyze_income(
        EVENTS, CLASSES, period(classes=frozenset({"fiis"})), sectors=SECTORS, split="sector"
    )

    assert [(str(m.month), m.key, m.amount.amount) for m in asked.month_split] == [
        ("2026-01", "Tijolo", Decimal("30.00")),
        ("2026-02", "Tijolo", Decimal("30.00")),
    ]
    assert analyze_income(EVENTS, CLASSES, period()).month_split == []


# --- Subscrição junto do principal (ADR 0029): normal x subscrição e por código -------------

KNRI = {"KNRI11": AssetClass.FIIS, "KNRI13": AssetClass.FIIS, "KNRI12": AssetClass.FIIS}
GROUPS = {"KNRI13": "KNRI11", "KNRI12": "KNRI11"}
KNRI_EVENTS = [
    event("2026-01-14", "KNRI11", IncomeKind.FII_INCOME, "10.00"),
    event("2026-01-14", "KNRI13", IncomeKind.FII_INCOME, "2.00"),
    event("2026-02-13", "KNRI11", IncomeKind.FII_INCOME, "10.00"),
    event("2026-02-13", "KNRI13", IncomeKind.FII_INCOME, "3.00"),
    event("2026-02-13", "KNRI12", IncomeKind.FII_INCOME, "1.00"),
    event("2026-03-13", "KNRI11", IncomeKind.FII_INCOME, "10.00"),
]


def test_the_total_of_the_fund_still_counts_the_subscription() -> None:
    result = analyze_income(KNRI_EVENTS, KNRI, period(), groups=GROUPS)

    assert result.totals[BRL].total == Money(Decimal("36.00"), BRL)
    assert [g.key for g in result.by_ticker] == ["KNRI11"]


def test_the_period_is_split_between_normal_and_subscription_income() -> None:
    result = analyze_income(KNRI_EVENTS, KNRI, period(), groups=GROUPS)

    by_origin = {g.key: g for g in result.by_origin}
    assert by_origin["main"].total == Money(Decimal("30.00"), BRL)
    assert by_origin["subscription"].total == Money(Decimal("6.00"), BRL)
    assert by_origin["subscription"].months_paid == 2
    assert by_origin["main"].months_paid == 3
    assert by_origin["subscription"].share.quantize(Decimal("0.0001")) == Decimal("0.1667")


def test_without_groups_everything_is_normal_income() -> None:
    result = analyze_income(KNRI_EVENTS, KNRI, period())

    assert [(g.key, g.total.amount) for g in result.by_origin] == [("main", Decimal("36.00"))]
    assert [(g.key, g.total.amount) for g in result.by_code] == [
        ("KNRI11", Decimal("30.00")),
        ("KNRI13", Decimal("5.00")),
        ("KNRI12", Decimal("1.00")),
    ]


def test_each_code_of_the_group_has_its_own_total() -> None:
    result = analyze_income(KNRI_EVENTS, KNRI, period(), groups=GROUPS)

    assert [(g.key, g.total.amount, g.months_paid) for g in result.by_code] == [
        ("KNRI11", Decimal("30.00"), 3),
        ("KNRI13", Decimal("5.00"), 2),
        ("KNRI12", Decimal("1.00"), 1),
    ]


@pytest.mark.parametrize("split", ["origin", "code"])
def test_the_split_by_origin_or_code_adds_up_to_each_month(split: income_analysis.Split) -> None:
    result = analyze_income(KNRI_EVENTS, KNRI, period(), split=split, groups=GROUPS)

    for month in result.by_month:
        parts = [p.amount.amount for p in result.month_split if p.month == month.month]
        assert sum(parts, Decimal(0)) == month.amount.amount


def test_the_origin_split_shows_normal_and_subscription_month_by_month() -> None:
    result = analyze_income(KNRI_EVENTS, KNRI, period(), split="origin", groups=GROUPS)

    assert [(str(m.month), m.key, m.amount.amount) for m in result.month_split] == [
        ("2026-01", "main", Decimal("10.00")),
        ("2026-01", "subscription", Decimal("2.00")),
        ("2026-02", "main", Decimal("10.00")),
        ("2026-02", "subscription", Decimal("4.00")),
        ("2026-03", "main", Decimal("10.00")),
    ]


def test_filtering_by_code_keeps_only_that_receipt() -> None:
    result = analyze_income(
        KNRI_EVENTS, KNRI, period(codes=frozenset({"KNRI13"})), split="code", groups=GROUPS
    )

    assert result.totals[BRL].total == Money(Decimal("5.00"), BRL)
    assert [(g.key, g.total.amount) for g in result.by_origin] == [
        ("subscription", Decimal("5.00"))
    ]
    assert [(str(m.month), m.key, m.amount.amount) for m in result.month_split] == [
        ("2026-01", "KNRI13", Decimal("2.00")),
        ("2026-02", "KNRI13", Decimal("3.00")),
    ]
    # O filtro por ativo (o principal) segue valendo junto com o do código.
    other = analyze_income(
        KNRI_EVENTS,
        KNRI,
        period(codes=frozenset({"KNRI13"}), tickers=frozenset({"ITSA4"})),
        groups=GROUPS,
    )
    assert other.totals == {}


def test_the_code_choices_keep_every_code_when_filtering() -> None:
    result = analyze_income(KNRI_EVENTS, KNRI, period(codes=frozenset({"KNRI13"})), groups=GROUPS)

    assert [(o.code, o.main) for o in result.available_codes] == [
        ("KNRI11", "KNRI11"),
        ("KNRI12", "KNRI11"),
        ("KNRI13", "KNRI11"),
    ]


def test_the_rolling_average_follows_the_code_filter() -> None:
    result = analyze_income(KNRI_EVENTS, KNRI, period(codes=frozenset({"KNRI13"})), groups=GROUPS)

    cents = Decimal("0.01")
    assert [(str(r.month), r.amount.amount.quantize(cents)) for r in result.rolling_average] == [
        ("2026-01", Decimal("2.00")),
        ("2026-02", Decimal("2.50")),
        ("2026-03", Decimal("1.67")),
    ]
