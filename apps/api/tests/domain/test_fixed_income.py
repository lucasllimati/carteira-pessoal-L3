from datetime import date, timedelta
from decimal import Decimal, localcontext

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.fixed_income import (
    Assumptions,
    Indexer,
    IndexKind,
    TreasuryBond,
    TreasuryPrice,
    accumulated_pct,
    annualized_daily_pct,
    business_days,
    project,
    treasury_bond_from_label,
    treasury_value,
)
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind, curve_basis
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def entry(day: date, kind: HoldingEntryKind, amount: str) -> HoldingEntry:
    return HoldingEntry(day, kind, brl(amount))


NO_PREMISE = Assumptions(cdi_annual_pct=None, ipca_annual_pct=None)


def expected(value: str, annual: str, days: int) -> Decimal:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        factor = (1 + Decimal(annual) / 100) ** (Decimal(days) / 252)
        return (Decimal(value) * factor).quantize(Decimal("0.01"))


# --- dias úteis -----------------------------------------------------------------------


def test_business_days_skip_weekends_and_national_holidays() -> None:
    # 05/01/2026 (segunda) a 12/01/2026 (segunda): 5 dias úteis.
    assert business_days(date(2026, 1, 5), date(2026, 1, 12)) == 5
    # Natal (sexta, 25/12/2026) fora.
    assert business_days(date(2026, 12, 21), date(2026, 12, 28)) == 4
    assert business_days(date(2026, 1, 12), date(2026, 1, 5)) == 0


def test_business_days_over_a_year_are_close_to_252() -> None:
    assert 245 <= business_days(date(2027, 1, 1), date(2028, 1, 1)) <= 255


# --- indexador ------------------------------------------------------------------------


def test_indexer_accepts_the_three_kinds() -> None:
    assert Indexer(IndexKind.PREFIXED, Decimal("12.5")).rate == Decimal("12.5")
    assert Indexer("cdi", Decimal(110)).kind is IndexKind.CDI
    assert Indexer(IndexKind.IPCA, Decimal(0)).rate == 0


@pytest.mark.parametrize(
    ("kind", "rate"),
    [
        (IndexKind.PREFIXED, "0"),
        (IndexKind.PREFIXED, "100.01"),
        (IndexKind.CDI, "0"),
        (IndexKind.CDI, "300.01"),
        (IndexKind.IPCA, "-0.01"),
        (IndexKind.IPCA, "30.01"),
        (IndexKind.SELIC, "-0.01"),
        (IndexKind.SELIC, "10.01"),
        (IndexKind.CDI, "100.00001"),
        (IndexKind.CDI, "NaN"),
    ],
)
def test_indexer_rejects_rates_out_of_range(kind: IndexKind, rate: str) -> None:
    with pytest.raises(InvalidTransactionError):
        Indexer(kind, Decimal(rate))


def test_indexer_rejects_unknown_kind_and_float() -> None:
    with pytest.raises(InvalidTransactionError):
        Indexer("igpm", Decimal(1))  # type: ignore[arg-type]
    with pytest.raises(InvalidTransactionError):
        Indexer(IndexKind.CDI, 100.0)  # type: ignore[arg-type]


# --- premissas ------------------------------------------------------------------------


def test_recent_cdi_average_is_annualized_over_252_days() -> None:
    daily = [Decimal("0.05"), Decimal("0.05"), Decimal("0.05")]
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        assert annualized_daily_pct(daily) == ((1 + Decimal("0.0005")) ** 252 - 1) * 100
    assert annualized_daily_pct([]) is None


def test_ipca_of_twelve_months_is_compounded() -> None:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        assert (
            accumulated_pct([Decimal("1"), Decimal("-0.5")])
            == (Decimal("1.01") * Decimal("0.995") - 1) * 100
        )
    assert accumulated_pct([]) is None


# --- base da curva --------------------------------------------------------------------


def test_curve_starts_at_the_last_balance_and_adds_later_flows() -> None:
    entries = [
        entry(date(2026, 1, 5), HoldingEntryKind.DEPOSIT, "1000"),
        entry(date(2026, 3, 2), HoldingEntryKind.BALANCE, "1030"),
        entry(date(2026, 4, 1), HoldingEntryKind.DEPOSIT, "500"),
        entry(date(2026, 5, 4), HoldingEntryKind.WITHDRAWAL, "200"),
    ]
    assert curve_basis(entries, Currency.BRL) == [
        (date(2026, 3, 2), Decimal("1030")),
        (date(2026, 4, 1), Decimal("500")),
        (date(2026, 5, 4), Decimal("-200")),
    ]


def test_curve_without_balance_uses_every_flow() -> None:
    entries = [
        entry(date(2026, 1, 5), HoldingEntryKind.DEPOSIT, "1000"),
        entry(date(2026, 2, 2), HoldingEntryKind.DEPOSIT, "100"),
    ]
    assert curve_basis(entries, Currency.BRL) == [
        (date(2026, 1, 5), Decimal("1000")),
        (date(2026, 2, 2), Decimal("100")),
    ]


def test_closed_or_emptied_holding_has_no_curve() -> None:
    closed = [
        entry(date(2026, 1, 5), HoldingEntryKind.DEPOSIT, "1000"),
        entry(date(2026, 2, 2), HoldingEntryKind.CLOSE, "0"),
    ]
    emptied = [
        entry(date(2026, 1, 5), HoldingEntryKind.DEPOSIT, "1000"),
        entry(date(2026, 2, 2), HoldingEntryKind.WITHDRAWAL, "1100"),
    ]
    assert curve_basis(closed, Currency.BRL) == []
    assert curve_basis(emptied, Currency.BRL) == []
    assert curve_basis([], Currency.BRL) == []


# --- projeção -------------------------------------------------------------------------

START = date(2027, 1, 4)
MATURITY = date(2029, 1, 2)


def test_prefixed_compounds_the_annual_rate_over_business_days() -> None:
    flows = [(START, Decimal(1000))]
    days = business_days(START, MATURITY)
    result = project(
        flows, MATURITY, Indexer(IndexKind.PREFIXED, Decimal(12)), NO_PREMISE, today=START
    )
    assert result == brl(str(expected("1000", "12", days)))


def test_ipca_plus_combines_the_premise_with_the_real_rate() -> None:
    flows = [(START, Decimal(1000))]
    days = business_days(START, MATURITY)
    premise = Assumptions(cdi_annual_pct=None, ipca_annual_pct=Decimal("4.5"))
    result = project(flows, MATURITY, Indexer(IndexKind.IPCA, Decimal(6)), premise, today=START)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        combined = Decimal("1.045") * Decimal("1.06")
        factor = combined ** (Decimal(days) / 252)
        assert result == brl(str((1000 * factor).quantize(Decimal("0.01"))))


def test_ipca_without_premise_is_unknown() -> None:
    flows = [(START, Decimal(1000))]
    assert project(flows, MATURITY, Indexer(IndexKind.IPCA, Decimal(6)), NO_PREMISE, START) is None


def test_hundred_percent_of_cdi_follows_the_cdi_premise() -> None:
    flows = [(START, Decimal(1000))]
    days = business_days(START, MATURITY)
    premise = Assumptions(cdi_annual_pct=Decimal(14), ipca_annual_pct=None)
    result = project(flows, MATURITY, Indexer(IndexKind.CDI, Decimal(100)), premise, today=START)
    assert result == brl(str(expected("1000", "14", days)))


def test_percent_of_cdi_applies_to_the_daily_rate() -> None:
    flows = [(START, Decimal(1000))]
    days = business_days(START, MATURITY)
    premise = Assumptions(cdi_annual_pct=Decimal(14), ipca_annual_pct=None)
    result = project(flows, MATURITY, Indexer(IndexKind.CDI, Decimal(110)), premise, today=START)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        daily = (Decimal("1.14") ** (Decimal(1) / 252) - 1) * Decimal("1.1")
        assert result == brl(str((1000 * (1 + daily) ** days).quantize(Decimal("0.01"))))


def test_cdi_without_premise_is_unknown() -> None:
    flows = [(START, Decimal(1000))]
    assert project(flows, MATURITY, Indexer(IndexKind.CDI, Decimal(100)), NO_PREMISE, START) is None


def test_past_cdi_days_use_the_published_rate() -> None:
    # De segunda a sexta: 4 dias úteis já passados com a taxa publicada, nada de premissa.
    monday, friday = date(2026, 1, 5), date(2026, 1, 9)
    published = {date(2026, 1, d): Decimal("0.05") for d in range(5, 9)}
    premise = Assumptions(cdi_annual_pct=Decimal(50), ipca_annual_pct=None)
    result = project(
        [(monday, Decimal(1000))],
        friday,
        Indexer(IndexKind.CDI, Decimal(100)),
        premise,
        today=friday,
        published_daily=published,
    )
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        assert result == brl(str((1000 * Decimal("1.0005") ** 4).quantize(Decimal("0.01"))))


def test_selic_plus_rate_uses_the_published_selic_and_the_premise_ahead() -> None:
    # 4 dias úteis publicados (segunda a quinta) e 5 pela premissa (sexta a quinta).
    monday, friday, until = date(2026, 1, 5), date(2026, 1, 9), date(2026, 1, 16)
    published = {date(2026, 1, d): Decimal("0.05") for d in range(5, 9)}
    premise = Assumptions(None, None, selic_annual_pct=Decimal(14))
    selic = Indexer(IndexKind.SELIC, Decimal("0.116"))

    result = project(
        [(monday, Decimal(100_000))], until, selic, premise, friday, published_daily=published
    )

    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        spread = Decimal("1.00116") ** (Decimal(9) / 252)
        ahead = Decimal("1.14") ** (Decimal(5) / 252)
        value = 100_000 * Decimal("1.0005") ** 4 * ahead * spread
        assert result == brl(str(value.quantize(Decimal("0.01"))))


def test_selic_without_a_premise_has_no_projection() -> None:
    selic = Indexer(IndexKind.SELIC, Decimal(0))
    cdi_only = Assumptions(cdi_annual_pct=Decimal(14), ipca_annual_pct=None)

    assert project([(START, Decimal(1000))], MATURITY, selic, cdi_only, START) is None


def test_plain_selic_yields_the_same_as_the_whole_cdi_at_the_same_rate() -> None:
    premise = Assumptions(Decimal(14), None, selic_annual_pct=Decimal(14))
    flows = [(START, Decimal(1000))]

    selic = project(flows, MATURITY, Indexer(IndexKind.SELIC, Decimal(0)), premise, START)

    assert selic == project(flows, MATURITY, Indexer(IndexKind.CDI, Decimal(100)), premise, START)


def test_many_flows_over_long_cdi_history_stay_fast() -> None:
    # 3 mil aportes e uns 20 anos de CDI publicado: custo por fluxo O(log n).
    import time  # noqa: PLC0415

    first = date(2006, 1, 2)
    published = {first + timedelta(days=i): Decimal("0.04") for i in range(7300)}
    flows = [(first + timedelta(days=2 * i), Decimal(10)) for i in range(3000)]
    premise = Assumptions(cdi_annual_pct=Decimal(14), ipca_annual_pct=None)
    started = time.perf_counter()
    result = project(
        flows,
        date(2030, 1, 2),
        Indexer(IndexKind.CDI, Decimal(100)),
        premise,
        today=date(2026, 1, 2),
        published_daily=published,
    )
    assert result is not None
    assert time.perf_counter() - started < 5


def test_absurd_values_do_not_raise_in_the_application_layer() -> None:
    flows = [(START, Decimal(10) ** 30)]
    with pytest.raises(ArithmeticError):
        project(
            flows, date(2100, 1, 4), Indexer(IndexKind.PREFIXED, Decimal(100)), NO_PREMISE, START
        )


def test_flows_are_projected_from_their_own_dates() -> None:
    later = date(2028, 1, 3)
    flows = [(START, Decimal(1000)), (later, Decimal(500)), (later, Decimal(-100))]
    result = project(flows, MATURITY, Indexer(IndexKind.PREFIXED, Decimal(10)), NO_PREMISE, START)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        first = Decimal(1000) * Decimal("1.1") ** (Decimal(business_days(START, MATURITY)) / 252)
        second = Decimal(400) * Decimal("1.1") ** (Decimal(business_days(later, MATURITY)) / 252)
        assert result == brl(str((first + second).quantize(Decimal("0.01"))))


def test_nothing_to_project_without_flows_or_before_the_start() -> None:
    prefixed = Indexer(IndexKind.PREFIXED, Decimal(10))
    assert project([], MATURITY, prefixed, NO_PREMISE, START) is None
    assert project([(MATURITY, Decimal(1))], START, prefixed, NO_PREMISE, START) is None


@given(
    st.decimals(min_value=Decimal("0.01"), max_value=Decimal(1_000_000), places=2),
    st.decimals(min_value=Decimal("0.01"), max_value=Decimal(100), places=2),
)
def test_projection_never_loses_money_with_positive_rate(value: Decimal, rate: Decimal) -> None:
    result = project(
        [(START, value)], MATURITY, Indexer(IndexKind.PREFIXED, rate), NO_PREMISE, START
    )
    assert result is not None
    assert result.amount >= value


# --- Tesouro --------------------------------------------------------------------------


def test_treasury_labels_map_to_known_bonds() -> None:
    assert treasury_bond_from_label("Tesouro IPCA+") is TreasuryBond.IPCA
    assert treasury_bond_from_label("Tesouro IPCA+ com Juros Semestrais") is (
        TreasuryBond.IPCA_COUPON
    )
    assert treasury_bond_from_label("Tesouro Selic") is TreasuryBond.SELIC
    assert treasury_bond_from_label("Tesouro Qualquer") is None


def test_treasury_value_is_redemption_price_times_quantity() -> None:
    price = TreasuryPrice(
        bond=TreasuryBond.PREFIXED,
        maturity=date(2029, 1, 1),
        base_date=date(2026, 12, 7),
        redemption_price=Decimal("763.32"),
        redemption_rate=Decimal("14.07"),
    )
    assert treasury_value(price, Decimal("2.37")) == brl("1809.07")


def test_treasury_price_must_be_positive() -> None:
    with pytest.raises(InvalidTransactionError):
        TreasuryPrice(
            bond=TreasuryBond.SELIC,
            maturity=date(2029, 3, 1),
            base_date=date(2026, 12, 7),
            redemption_price=Decimal(0),
            redemption_rate=None,
        )
