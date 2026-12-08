"""Rentabilidade ponderada no tempo e índices de comparação (ADR 0015)."""

from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.returns import (
    Flows,
    cash_flows,
    close_index,
    converted_closes,
    in_reais,
    max_drawdown,
    monthly_index,
    monthly_returns,
    period_pct,
    rate_index,
    time_weighted,
    yearly_returns,
)
from carteira.domain.portfolio.value_history import ValuePoint

BRL = Currency.BRL
D1, D2, D3, D4 = date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 4), date(2026, 3, 5)


def brl(value: str) -> Money:
    return Money(Decimal(value), BRL)


def point(day: date, market: str, income: str = "0") -> ValuePoint:
    return ValuePoint(day, BRL, brl(market), brl(market), brl(income), 0)


def indexes(points: list[ValuePoint], flows: dict[date, Flows]) -> list[str]:
    return [f"{p.index:.2f}" for p in time_weighted(points, flows)]


def test_a_contribution_is_not_a_gain() -> None:
    points = [point(D1, "1000"), point(D2, "2000")]
    flows = {D1: Flows(Decimal(1000), Decimal(0)), D2: Flows(Decimal(1000), Decimal(0))}

    assert indexes(points, flows) == ["100.00", "100.00"]


def test_a_price_rise_is_a_gain() -> None:
    points = [point(D1, "1000"), point(D2, "1100")]

    assert indexes(points, {D1: Flows(Decimal(1000), Decimal(0))}) == ["100.00", "110.00"]


def test_selling_everything_on_a_down_day_is_that_day_loss() -> None:
    points = [point(D1, "1000"), point(D2, "0"), point(D3, "0")]
    flows = {D1: Flows(Decimal(1000), Decimal(0)), D2: Flows(Decimal(0), Decimal(990))}

    assert indexes(points, flows) == ["100.00", "99.00", "99.00"]


def test_a_large_contribution_on_a_small_base_does_not_inflate() -> None:
    # 100 parados; compra 1000 que fecha o dia valendo 1010: 10 sobre 1100.
    points = [point(D1, "100"), point(D2, "1110")]
    flows = {D1: Flows(Decimal(100), Decimal(0)), D2: Flows(Decimal(1000), Decimal(0))}

    assert indexes(points, flows) == ["100.00", "100.91"]


def test_income_is_return() -> None:
    points = [point(D1, "1000"), point(D2, "1000", income="10")]

    assert indexes(points, {D1: Flows(Decimal(1000), Decimal(0))}) == ["100.00", "101.00"]


def test_the_series_starts_at_the_first_investment() -> None:
    points = [point(D1, "0"), point(D2, "500"), point(D3, "550")]

    result = time_weighted(points, {D2: Flows(Decimal(500), Decimal(0))})

    assert [p.day for p in result] == [D2, D3]
    assert f"{result[-1].index:.2f}" == "110.00"


def test_drawdown_is_the_fall_from_the_peak() -> None:
    points = [point(D1, "100"), point(D2, "120"), point(D3, "90"), point(D4, "130")]

    result = time_weighted(points, {D1: Flows(Decimal(100), Decimal(0))})

    assert [f"{p.drawdown:.2f}" for p in result] == ["0.00", "0.00", "-25.00", "0.00"]
    assert f"{max_drawdown(result):.2f}" == "-25.00"


def test_monthly_returns_chain_month_end_to_month_end() -> None:
    points = [
        point(date(2026, 1, 15), "1000"),
        point(date(2026, 1, 30), "1050"),
        point(date(2026, 2, 27), "1155"),
        point(date(2026, 3, 31), "1039.5"),
    ]

    result = monthly_returns(
        time_weighted(points, {date(2026, 1, 15): Flows(Decimal(1000), Decimal(0))})
    )

    assert [(str(m.month), f"{m.pct:.2f}") for m in result] == [
        ("2026-01", "5.00"),
        ("2026-02", "10.00"),
        ("2026-03", "-10.00"),
    ]


def test_cdi_compounds_each_day_before_the_point() -> None:
    rates = {D1: Decimal(1), D2: Decimal(1), D3: Decimal(1)}

    assert [f"{v:.4f}" for v in rate_index([D1, D2, D3], rates)] == [
        "100.0000",
        "101.0000",
        "102.0100",
    ]


def test_the_index_closes_start_at_the_first_close() -> None:
    closes = {D2: Decimal(100), D4: Decimal(110)}

    assert close_index([D1, D2, D3, D4], closes) == [
        None,
        Decimal(100),
        Decimal(100),
        Decimal(110),
    ]


def test_ipca_enters_month_by_month_after_the_start() -> None:
    days = [date(2026, 1, 15), date(2026, 2, 20), date(2026, 3, 10), date(2026, 4, 5)]
    monthly = {
        YearMonth(2026, 1): Decimal("0.9"),
        YearMonth(2026, 2): Decimal("0.5"),
        YearMonth(2026, 3): Decimal("-0.2"),
    }

    assert [f"{v:.3f}" for v in monthly_index(days, monthly)] == [
        "100.000",
        "100.500",
        "100.299",
        "100.299",
    ]


def test_cash_flows_take_buys_with_fees_sales_net_and_paid_subscriptions() -> None:
    entries = [
        Trade(D1, "ITSA4", TradeSide.BUY, Decimal(10), brl("100"), brl("1")),
        Trade(D2, "ITSA4", TradeSide.SELL, Decimal(5), brl("120"), brl("1")),
        CorporateEvent(D3, "ITSA4", CorporateEventKind.SUBSCRIPTION, Decimal(2), BRL, brl("50")),
        CorporateEvent(D3, "ITSA4", CorporateEventKind.BONUS, Decimal(1), BRL, brl("10")),
        Trade(
            D4,
            "AAPL",
            TradeSide.BUY,
            Decimal(1),
            Money(Decimal(200), Currency.USD),
            Money(Decimal(0), Currency.USD),
        ),
        Trade(D4, "BBAS3", TradeSide.BUY, Decimal(1), brl("30"), brl("0")),
    ]

    flows = cash_flows(entries, BRL, include={"ITSA4"}.__contains__)

    assert flows == {
        D1: Flows(Decimal("1001"), Decimal(0)),
        D2: Flows(Decimal(0), Decimal("599")),
        D3: Flows(Decimal("100"), Decimal(0)),
    }


@given(
    st.lists(
        st.decimals(min_value=1, max_value=10**6, places=2, allow_nan=False, allow_infinity=False),
        min_size=2,
        max_size=30,
    )
)
def test_without_flows_the_index_follows_the_value(values: list[Decimal]) -> None:
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(len(values))]
    points = [point(day, str(value)) for day, value in zip(days, values, strict=True)]

    result = time_weighted(points, {days[0]: Flows(values[0], Decimal(0))})

    expected = Decimal(100) * values[-1] / values[0]
    assert abs(result[-1].index - expected) < Decimal("0.0001")
    assert all(p.drawdown <= 0 for p in result)


def test_yearly_returns_chain_year_end_to_year_end() -> None:
    points = [
        point(date(2025, 6, 2), "1000"),
        point(date(2025, 12, 31), "1100"),
        point(date(2026, 3, 31), "990"),
    ]

    result = yearly_returns(
        time_weighted(points, {date(2025, 6, 2): Flows(Decimal(1000), Decimal(0))})
    )

    assert [(y.year, f"{y.pct:.2f}") for y in result] == [(2025, "10.00"), (2026, "-10.00")]


def test_income_paid_after_selling_everything_counts_on_the_next_investment() -> None:
    points = [
        point(D1, "1000"),
        point(D2, "0"),
        point(D3, "0", income="10"),
        point(D4, "1000", income="10"),
    ]
    flows = {
        D1: Flows(Decimal(1000), Decimal(0)),
        D2: Flows(Decimal(0), Decimal(1000)),
        D4: Flows(Decimal(1000), Decimal(0)),
    }

    assert indexes(points, flows) == ["100.00", "100.00", "100.00", "101.00"]


def test_buying_again_after_selling_everything_starts_from_the_new_money() -> None:
    points = [point(D1, "1000"), point(D2, "0"), point(D3, "500"), point(D4, "550")]
    flows = {
        D1: Flows(Decimal(1000), Decimal(0)),
        D2: Flows(Decimal(0), Decimal(1000)),
        D3: Flows(Decimal(500), Decimal(0)),
    }

    assert indexes(points, flows) == ["100.00", "100.00", "100.00", "110.00"]


def test_a_write_off_to_zero_does_not_break_the_months() -> None:
    points = [
        point(date(2026, 1, 30), "1000"),
        point(date(2026, 2, 27), "0"),
        point(date(2026, 3, 31), "0"),
    ]

    result = time_weighted(points, {date(2026, 1, 30): Flows(Decimal(1000), Decimal(0))})

    assert [(str(m.month), f"{m.pct:.2f}") for m in monthly_returns(result)] == [
        ("2026-01", "0.00"),
        ("2026-02", "-100.00"),
    ]
    assert [y.year for y in yearly_returns(result)] == [2026]


def test_cdi_starting_after_the_portfolio_is_no_comparison() -> None:
    days = [date(2026, 1, 5), date(2026, 3, 2)]

    assert rate_index(days, {date(2026, 2, 2): Decimal(1)}) == [None, None]


def test_a_hole_in_the_cdi_is_no_comparison() -> None:
    days = [date(2026, 1, 5), date(2026, 6, 1)]
    rates = {date(2026, 1, 5): Decimal(1), date(2026, 5, 29): Decimal(1)}

    assert rate_index(days, rates) == [None, None]


def test_a_missing_ipca_month_in_the_middle_is_no_comparison() -> None:
    days = [date(2026, 1, 15), date(2026, 4, 5)]
    monthly = {YearMonth(2026, 2): Decimal("0.5"), YearMonth(2026, 4): Decimal("0.1")}

    assert monthly_index(days, monthly) == [None, None]


def test_the_period_total_needs_the_first_point() -> None:
    assert f"{period_pct([Decimal(100), None, Decimal(110)]):.2f}" == "10.00"
    assert period_pct([None, Decimal(100), Decimal(110)]) is None
    assert period_pct([Decimal(100)]) is None


def test_ipca_without_the_recent_months_is_no_comparison() -> None:
    days = [date(2025, 3, 10), date(2026, 11, 30)]
    old = {YearMonth(2020, 1): Decimal("0.2"), YearMonth(2020, 2): Decimal("0.3")}

    assert monthly_index(days, old) == [None, None]


def test_converted_closes_use_the_rate_of_the_day_or_the_last_one_before() -> None:
    closes = {date(2026, 1, 5): Decimal(100), date(2026, 1, 7): Decimal(110)}
    rates = {date(2026, 1, 5): Decimal(5), date(2026, 1, 6): Decimal(6)}

    result = converted_closes(closes, rates)

    assert result == {date(2026, 1, 5): Decimal(500), date(2026, 1, 7): Decimal(660)}


def test_converted_closes_skip_days_without_a_recent_rate() -> None:
    closes = {date(2026, 1, 2): Decimal(100), date(2026, 3, 2): Decimal(100)}
    rates = {date(2026, 1, 5): Decimal(5)}

    assert converted_closes(closes, rates) == {}


def test_an_absurd_close_is_left_out_instead_of_breaking_the_index() -> None:
    closes = {D1: Decimal("0.00000001"), D2: Decimal("1E+18"), D3: Decimal("0.00000002")}

    result = close_index([D1, D2, D3], closes)

    assert result == [Decimal("100"), None, Decimal("200")]


# Carteira inteira em reais: o dólar pela PTAX de cada dia (ADR 0019)

USD = Currency.USD


def usd_point(day: date, market: str, income: str = "0", invested: str | None = None) -> ValuePoint:
    def usd(value: str) -> Money:
        return Money(Decimal(value), USD)

    return ValuePoint(day, USD, usd(invested or market), usd(market), usd(income), 0)


def amounts(points: list[ValuePoint]) -> list[tuple[date, str, str]]:
    return [
        (p.point_date, f"{p.market_value.amount:.2f}", f"{p.income.amount:.2f}") for p in points
    ]


def test_dollar_points_are_converted_by_the_ptax_of_each_day() -> None:
    usd = [usd_point(D1, "100"), usd_point(D2, "100")]
    ptax = {D1: Decimal("5.0"), D2: Decimal("5.5")}

    combined = in_reais([], usd, {}, {D1: Flows(Decimal(100), Decimal(0))}, ptax)

    assert combined is not None
    points, flows = combined
    assert amounts(points) == [(D1, "500.00", "0.00"), (D2, "550.00", "0.00")]
    assert all(p.currency is BRL for p in points)
    assert flows == {D1: Flows(Decimal(500), Decimal(0))}
    # Em reais, a alta do dólar é rentabilidade
    assert indexes(points, flows) == ["100.00", "110.00"]


def test_both_currencies_add_up_on_the_same_day() -> None:
    brl_points = [point(D1, "1000"), point(D2, "1100")]
    usd = [usd_point(D1, "100"), usd_point(D2, "100")]
    flows_brl = {D1: Flows(Decimal(1000), Decimal(0))}
    flows_usd = {D1: Flows(Decimal(100), Decimal(0))}
    ptax = {D1: Decimal(5), D2: Decimal(5)}

    combined = in_reais(brl_points, usd, flows_brl, flows_usd, ptax)

    assert combined is not None
    points, flows = combined
    assert amounts(points) == [(D1, "1500.00", "0.00"), (D2, "1600.00", "0.00")]
    assert flows == {D1: Flows(Decimal(1500), Decimal(0))}


def test_a_day_missing_in_one_market_keeps_its_last_value() -> None:
    """Feriado só na B3 (ou só em Nova York): a outra parte segue com o último valor."""
    brl_points = [point(D1, "1000"), point(D3, "1000")]
    usd = [usd_point(D1, "100"), usd_point(D2, "120"), usd_point(D3, "120")]
    ptax = {D1: Decimal(5), D2: Decimal(5), D3: Decimal(5)}

    combined = in_reais(brl_points, usd, {}, {}, ptax)

    assert combined is not None
    assert amounts(combined[0]) == [
        (D1, "1500.00", "0.00"),
        (D2, "1600.00", "0.00"),
        (D3, "1600.00", "0.00"),
    ]


def test_a_day_without_ptax_uses_the_last_one_up_to_a_week_before() -> None:
    usd = [usd_point(D1, "100"), usd_point(D4, "100")]
    ptax = {D1 - timedelta(days=3): Decimal(5), D3: Decimal(6)}

    combined = in_reais([], usd, {}, {D1: Flows(Decimal(100), Decimal(0))}, ptax)

    assert combined is not None
    points, flows = combined
    assert amounts(points) == [(D1, "500.00", "0.00"), (D4, "600.00", "0.00")]
    assert flows[D1].buys == Decimal(500)


def test_without_a_recent_ptax_there_is_no_total_in_reais() -> None:
    """Nunca a taxa de hoje num ponto antigo: sem PTAX recente, não há soma."""
    usd = [usd_point(D1, "100")]

    assert in_reais([], usd, {}, {}, {D1 - timedelta(days=8): Decimal(5)}) is None
    assert in_reais([], usd, {}, {}, {D2: Decimal(5)}) is None


def test_a_dollar_flow_without_ptax_blocks_the_total() -> None:
    usd = [usd_point(D2, "0")]
    flows_usd = {D1: Flows(Decimal(0), Decimal(100))}

    assert in_reais([], usd, {}, flows_usd, {D2: Decimal(5)}) is None


def test_dollar_income_keeps_the_rate_of_the_day_it_arrived() -> None:
    """Provento recebido vira caixa: não é reavaliado quando o dólar sobe depois."""
    usd = [usd_point(D1, "100"), usd_point(D2, "100", "10"), usd_point(D3, "100", "10")]
    ptax = {D1: Decimal(5), D2: Decimal(5), D3: Decimal(6)}

    combined = in_reais([], usd, {}, {}, ptax)

    assert combined is not None
    assert [i for _, _, i in amounts(combined[0])] == ["0.00", "50.00", "50.00"]


def test_without_dollars_the_reais_stay_as_they_are_and_need_no_ptax() -> None:
    brl_points = [point(D1, "1000"), point(D2, "1100")]
    flows_brl = {D1: Flows(Decimal(1000), Decimal(0))}

    combined = in_reais(brl_points, [], flows_brl, {}, {})

    assert combined == (brl_points, flows_brl)


def test_an_empty_dollar_position_needs_no_ptax() -> None:
    """Depois de vender tudo no exterior, os pontos em dólar zerados não pedem câmbio."""
    brl_points = [point(D1, "1000"), point(D2, "1000")]
    usd = [usd_point(D1, "0", invested="0"), usd_point(D2, "0", invested="0")]

    combined = in_reais(brl_points, usd, {}, {}, {})

    assert combined is not None
    assert amounts(combined[0]) == [(D1, "1000.00", "0.00"), (D2, "1000.00", "0.00")]
