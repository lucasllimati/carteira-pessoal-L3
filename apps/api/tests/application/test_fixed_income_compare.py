"""Comparador de renda fixa (caso rf-002): líquido por opção e CDB equivalente."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.application.fixed_income import Premises
from carteira.application.fixed_income_compare import Option, Outcome, compare, nets_on, shifted
from carteira.domain.fixed_income import Assumptions, Indexer, IndexKind
from carteira.domain.tax.fixed_income import TaxRegime

pytestmark = pytest.mark.fiscal

PREMISES = Assumptions(Decimal("14.90"), Decimal("4.50"), Decimal("15.00"))
BEFORE = date(2026, 11, 16)  # aplicação pela regra antiga: a letra é isenta
AFTER = date(2027, 1, 4)  # aplicação pela lei nova: 5%
AMOUNT = Decimal("10000.00")


def option(kind: IndexKind, rate: str, regime: TaxRegime = TaxRegime.REGRESSIVE) -> Option:
    return Option(Indexer(kind, Decimal(rate)), regime)


def one(today: date, until: date, chosen: Option, amount: Decimal = AMOUNT) -> Outcome:
    [found] = compare(amount, today, until, [chosen], PREMISES)
    assert found is not None
    return found


def test_a_cdb_is_equivalent_to_itself() -> None:
    found = one(BEFORE, date(2028, 11, 16), option(IndexKind.CDI, "100"))

    assert found.cdb_cdi_pct is not None
    assert found.cdb_cdi_pct.quantize(Decimal("0.001")) == Decimal("100.000")


@pytest.mark.parametrize(
    ("today", "until", "letter_tax", "cdb_tax"),
    [
        (BEFORE, date(2027, 5, 15), "0", "0.225"),  # 180 dias
        (BEFORE, date(2027, 5, 16), "0", "0.20"),  # 181 dias
        (BEFORE, date(2027, 11, 11), "0", "0.20"),  # 360 dias
        (BEFORE, date(2027, 11, 12), "0", "0.175"),  # 361 dias
        (BEFORE, date(2028, 11, 5), "0", "0.175"),  # 720 dias
        (BEFORE, date(2028, 11, 6), "0", "0.15"),  # 721 dias
        (BEFORE, date(2028, 11, 16), "0", "0.15"),  # 731 dias
        (AFTER, date(2028, 1, 4), "0.05", "0.175"),  # 365 dias, lei nova
    ],
)
def test_the_equivalent_cdb_leaves_the_same_net(
    today: date, until: date, letter_tax: str, cdb_tax: str
) -> None:
    letter = one(today, until, option(IndexKind.CDI, "90", TaxRegime.FLAT))
    assert letter.cdb_cdi_pct is not None
    rate = letter.cdb_cdi_pct.quantize(Decimal("0.0001"))
    cdb = one(today, until, option(IndexKind.CDI, str(rate)))

    assert letter.estimate.income_tax == (letter.estimate.yield_ * Decimal(letter_tax)).quantize(
        Decimal("0.01")
    )
    assert cdb.estimate.income_tax == (cdb.estimate.yield_ * Decimal(cdb_tax)).quantize(
        Decimal("0.01")
    )
    assert abs(cdb.estimate.net - letter.estimate.net) <= Decimal("0.02")


def test_the_iof_enters_the_equivalence_before_thirty_days() -> None:
    found = one(BEFORE, date(2026, 11, 26), option(IndexKind.CDI, "100"))

    assert found.estimate.iof > 0
    assert found.cdb_cdi_pct is not None
    assert found.cdb_cdi_pct.quantize(Decimal("0.01")) == Decimal("100.00")


def test_the_rates_do_not_depend_on_the_amount() -> None:
    chosen = option(IndexKind.PREFIXED, "12")
    small = one(BEFORE, date(2028, 11, 16), chosen, Decimal("1.00"))
    large = one(BEFORE, date(2028, 11, 16), chosen, Decimal("500000.00"))

    assert small.net_annual_pct == large.net_annual_pct
    assert small.cdb_cdi_pct == large.cdb_cdi_pct


def test_without_the_premise_only_that_option_is_empty() -> None:
    no_ipca = Assumptions(None, None, None)
    found = compare(
        AMOUNT,
        BEFORE,
        date(2028, 11, 16),
        [option(IndexKind.IPCA, "6"), option(IndexKind.PREFIXED, "12")],
        no_ipca,
    )

    assert found[0] is None
    assert found[1] is not None
    assert found[1].cdb_cdi_pct is None  # sem CDI não há equivalente


def test_a_term_without_business_days_earns_nothing() -> None:
    saturday, sunday = date(2026, 11, 14), date(2026, 11, 15)
    found = one(saturday, sunday, option(IndexKind.CDI, "100"))

    assert found.estimate.net == AMOUNT
    assert (found.net_annual_pct, found.cdb_cdi_pct) == (None, None)


@pytest.mark.parametrize(
    ("today", "until", "rate", "regime", "expected"),
    [
        (
            BEFORE,
            date(2028, 11, 16),
            "100",
            TaxRegime.REGRESSIVE,
            ("13165.68", "474.85", "12690.83", "12.79", "100.00"),
        ),
        (
            BEFORE,
            date(2028, 11, 16),
            "90",
            TaxRegime.FLAT,
            ("12808.61", "0.00", "12808.61", "13.32", "103.81"),
        ),
        (
            AFTER,
            date(2028, 1, 4),
            "100",
            TaxRegime.REGRESSIVE,
            ("11483.67", "259.64", "11224.03", "12.29", "100.00"),
        ),
        (
            AFTER,
            date(2028, 1, 4),
            "90",
            TaxRegime.FLAT,
            ("11325.94", "66.30", "11259.64", "12.65", "102.71"),
        ),
    ],
)
def test_the_table_of_the_case(
    today: date, until: date, rate: str, regime: TaxRegime, expected: tuple[str, ...]
) -> None:
    found = one(today, until, option(IndexKind.CDI, rate, regime))

    assert found.net_annual_pct is not None
    assert found.cdb_cdi_pct is not None
    cents = Decimal("0.01")
    assert (
        str(found.estimate.gross),
        str(found.estimate.income_tax),
        str(found.estimate.net),
        str(found.net_annual_pct.quantize(cents)),
        str(found.cdb_cdi_pct.quantize(cents)),
    ) == expected


@pytest.mark.parametrize(("until", "limit"), [(15, "0.03"), (16, "0")])
def test_the_letter_against_the_cdb_around_thirty_days(until: int, limit: str) -> None:
    """29 e 30 dias: o CDB equivalente carrega o IOF só até o 29º; a letra, nunca."""
    letter = one(BEFORE, date(2026, 12, until), option(IndexKind.CDI, "90", TaxRegime.FLAT))
    assert letter.estimate.iof == 0
    assert letter.cdb_cdi_pct is not None
    rate = letter.cdb_cdi_pct.quantize(Decimal("0.0001"))
    cdb = one(BEFORE, date(2026, 12, until), option(IndexKind.CDI, str(rate)))

    assert cdb.estimate.iof == (cdb.estimate.yield_ * Decimal(limit)).quantize(Decimal("0.01"))
    assert abs(cdb.estimate.net - letter.estimate.net) <= Decimal("0.02")


def test_each_day_of_the_curve_is_the_net_of_a_redemption_on_it() -> None:
    options = [option(IndexKind.CDI, "100"), option(IndexKind.CDI, "90", TaxRegime.FLAT)]
    days = [date(2027, 5, 16), date(2028, 11, 16)]

    rows = nets_on(AMOUNT, BEFORE, days, options, PREMISES)

    assert rows == [[one(BEFORE, day, chosen).estimate.net for chosen in options] for day in days]
    # Caso rf-002: as duas primeiras linhas da tabela.
    assert rows[1] == [Decimal("12690.83"), Decimal("12808.61")]


def test_the_curve_is_empty_only_where_the_premise_is_missing() -> None:
    options = [option(IndexKind.PREFIXED, "12"), option(IndexKind.IPCA, "6")]

    [[fixed, inflation]] = nets_on(
        AMOUNT, BEFORE, [date(2027, 11, 16)], options, Assumptions(Decimal("14.90"), None)
    )

    assert fixed is not None
    assert inflation is None


def test_a_scenario_moves_the_rates_and_never_goes_below_zero() -> None:
    found = Premises(Decimal("14.90"), 20, Decimal("4.50"), None, {}, Decimal("15.00"))

    moved = shifted(found, Decimal("-2"), Decimal("-5"))

    assert moved.assumptions == Assumptions(Decimal("12.90"), Decimal(0), Decimal("13.00"))
    assert shifted(found, Decimal(0), Decimal(0)) == found
    missing = Premises(None, 0, None, None, {})
    assert shifted(missing, Decimal(1), Decimal(1)) == missing
