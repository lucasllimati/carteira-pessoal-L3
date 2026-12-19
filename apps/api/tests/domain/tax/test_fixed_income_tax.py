"""IR e IOF estimados da renda fixa no resgate (caso rf-001)."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.tax.fixed_income import TaxRegime, net_estimate
from carteira.domain.tax.rules import NoRuleInForceError

pytestmark = pytest.mark.fiscal

D = Decimal


def one_lot(start: date, cost: str = "1000.00") -> list[tuple[date, Decimal]]:
    return [(start, D(cost))]


def test_regressive_table_by_the_days_since_the_application() -> None:
    """Lei 11.033/2004, art. 1º: 22,5% até 180 dias, 20% até 360, 17,5% até 720, 15% depois."""
    start = date(2025, 1, 2)
    cases = [
        (180, "22.50"),
        (181, "20.00"),
        (360, "20.00"),
        (361, "17.50"),
        (720, "17.50"),
        (721, "15.00"),
    ]
    for days, tax in cases:
        on = date.fromordinal(start.toordinal() + days)
        result = net_estimate(D("1100.00"), one_lot(start), TaxRegime.REGRESSIVE, on)
        assert (days, result.income_tax) == (days, D(tax))
        assert result.iof == D("0.00")
        assert result.net == D("1100.00") - D(tax)


def test_iof_comes_first_in_the_first_29_days() -> None:
    """Decreto 6.306/2007, art. 32 e anexo: 10 dias = 66% do rendimento; o IR incide
    sobre o que sobra: (10,00 - 6,60) * 22,5% = 0,765 -> 0,76 (meio para o par)."""
    start = date(2025, 3, 3)
    result = net_estimate(D("1010.00"), one_lot(start), TaxRegime.REGRESSIVE, date(2025, 3, 13))

    assert (result.iof, result.income_tax, result.net) == (D("6.60"), D("0.76"), D("1002.64"))


def test_no_iof_from_the_30th_day() -> None:
    start = date(2025, 3, 3)
    result = net_estimate(D("1010.00"), one_lot(start), TaxRegime.REGRESSIVE, date(2025, 4, 2))

    assert result.iof == D("0.00")


def test_each_application_keeps_its_own_term() -> None:
    """Dois lotes de R$ 1.000: o rendimento é rateado pelo custo; um com 800 dias (15%),
    outro com 100 dias (22,5%)."""
    on = date(2026, 12, 1)
    lots = [
        (date.fromordinal(on.toordinal() - 800), D("1000.00")),
        (date.fromordinal(on.toordinal() - 100), D("1000.00")),
    ]

    result = net_estimate(D("2200.00"), lots, TaxRegime.REGRESSIVE, on)

    assert result.income_tax == D("37.50")
    assert result.net == D("2162.50")


def test_exempt_titles_pay_nothing() -> None:
    """LCI, LCA, CRI e CRA emitidos e integralizados até 31/12/2026 (Lei 11.033/2004,
    art. 3º; Lei 15.588/2026, art. 38)."""
    result = net_estimate(
        D("1100.00"), one_lot(date(2026, 5, 4)), TaxRegime.EXEMPT, date(2027, 6, 1)
    )

    assert (result.iof, result.income_tax, result.net) == (D("0.00"), D("0.00"), D("1100.00"))


def test_titles_issued_from_2027_pay_five_percent() -> None:
    """Lei 15.588/2026, art. 36 e art. 40, IV: 5% na fonte sobre o rendimento."""
    result = net_estimate(D("1100.00"), one_lot(date(2027, 2, 1)), TaxRegime.FLAT, date(2027, 8, 2))

    assert (result.iof, result.income_tax, result.net) == (D("0.00"), D("5.00"), D("1095.00"))


def test_under_the_new_law_applications_until_2026_stay_exempt() -> None:
    """Lei 15.588/2026, art. 38: aplicação integralizada até 31/12/2026 segue isenta; a de
    2027 paga 5%. Rendimento de R$ 100 rateado: R$ 50 isentos e R$ 50 a 5%."""
    lots = [(date(2026, 12, 31), D("1000.00")), (date(2027, 1, 4), D("1000.00"))]

    result = net_estimate(D("2100.00"), lots, TaxRegime.FLAT, date(2027, 8, 2))
    old = net_estimate(D("1100.00"), one_lot(date(2026, 2, 1)), TaxRegime.FLAT, date(2026, 8, 3))

    assert result.income_tax == D("2.50")
    assert old.income_tax == D("0.00")


def test_the_five_percent_rule_does_not_exist_before_2027() -> None:
    with pytest.raises(NoRuleInForceError):
        net_estimate(D("1100.00"), one_lot(date(2027, 2, 1)), TaxRegime.FLAT, date(2026, 8, 3))


def test_iof_on_the_29th_day_and_on_the_same_day() -> None:
    """Tabela anexa: 29º dia = 3%; resgate no mesmo dia conta como o 1º (96%)."""
    start = date(2025, 3, 3)
    day29 = net_estimate(D("1010.00"), one_lot(start), TaxRegime.REGRESSIVE, date(2025, 4, 1))
    same = net_estimate(D("1010.00"), one_lot(start), TaxRegime.REGRESSIVE, start)

    assert day29.iof == D("0.30")
    assert same.iof == D("9.60")


def test_no_tax_without_yield() -> None:
    result = net_estimate(
        D("900.00"), one_lot(date(2025, 1, 2)), TaxRegime.REGRESSIVE, date(2025, 6, 2)
    )

    assert (result.income_tax, result.net) == (D("0.00"), D("900.00"))


def test_iof_only_on_the_lot_younger_than_30_days() -> None:
    """Dois lotes de R$ 1.000 (100 e 10 dias), rendimento de R$ 20 rateado: o de 10 dias
    paga IOF de 66% sobre R$ 10 (6,60) e IR de 22,5% sobre 3,40; o outro, só IR de 22,5%."""
    on = date(2025, 6, 2)
    lots = [
        (date.fromordinal(on.toordinal() - 100), D("1000.00")),
        (date.fromordinal(on.toordinal() - 10), D("1000.00")),
    ]

    result = net_estimate(D("2020.00"), lots, TaxRegime.REGRESSIVE, on)

    assert result.iof == D("6.60")
    assert result.income_tax == D("3.02")  # 2,25 + 0,765 = 3,015 (meio para o par)


def test_the_new_law_has_no_iof_even_in_the_first_days() -> None:
    result = net_estimate(
        D("1010.00"), one_lot(date(2027, 3, 1)), TaxRegime.FLAT, date(2027, 3, 11)
    )

    assert (result.iof, result.income_tax) == (D("0.00"), D("0.50"))
