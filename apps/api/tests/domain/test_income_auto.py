"""Proventos automáticos: do anúncio da B3 ao provento estimado (bruto, IRRF, líquido)."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.income import IncomeKind
from carteira.domain.income_auto import (
    Announcement,
    RealIncome,
    estimate,
    jcp_approvals,
    record_dates,
    ticker_from_isin,
    without_real,
)
from carteira.domain.money import Currency, Money

BRL = Currency.BRL


def jcp(
    rate: str, *, approved: date | None, pay: date = date(2026, 3, 2), com: date = date(2026, 2, 13)
) -> Announcement:
    return Announcement(
        ticker="ITSA4",
        kind=IncomeKind.JCP,
        rate=Decimal(rate),
        com_date=com,
        pay_date=pay,
        approved_on=approved,
        source_ref="BRITSAACNPR7|2026-02-13|2026-03-02|JCP",
    )


@pytest.mark.parametrize(
    ("isin", "ticker"),
    [
        ("BRITSAACNOR0", "ITSA3"),
        ("BRITSAACNPR7", "ITSA4"),
        ("BRPETRACNPA6", "PETR5"),
        ("BRUSIMACNPB8", "USIM6"),
        ("BRTAEECDAM10", "TAEE11"),
        ("BRHGLGCTF004", "HGLG11"),
    ],
)
def test_the_isin_gives_the_ticker(isin: str, ticker: str) -> None:
    assert ticker_from_isin(isin) == ticker


def test_a_code_with_a_digit_is_still_a_company() -> None:
    assert ticker_from_isin("BRB3SAACNOR6") == "B3SA3"


@pytest.mark.parametrize("isin", ["BRHGLGR26M17", "BRITSADBS003", "XX", "", "brITSAACNOR0"])
def test_receipts_rights_and_garbage_have_no_ticker(isin: str) -> None:
    assert ticker_from_isin(isin) is None


@pytest.mark.fiscal
def test_jcp_credited_in_2026_withholds_17_5_percent() -> None:
    """Caso jcp-001: 1.000 ações a R$ 0,0242425 = R$ 24,24 bruto; IRRF 17,5% = R$ 4,24;
    líquido R$ 20,00 (LC 224/2025)."""
    result = estimate(jcp("0.0242425", approved=date(2026, 1, 20)), Decimal(1000))

    assert result is not None
    assert result.gross == Money(Decimal("24.24"), BRL)
    assert result.withheld == Money(Decimal("4.24"), BRL)
    assert result.event.amount == Money(Decimal("20.00"), BRL)
    assert (result.event.ex_date, result.event.quantity) == (date(2026, 2, 13), Decimal(1000))


@pytest.mark.fiscal
def test_jcp_approved_in_2025_and_paid_in_2026_withholds_17_5_percent() -> None:
    """Caso jcp-001, 2º anúncio (dúvida 20, decidida pelo dono em 28/11/2026): a aprovação
    nem sempre é o crédito, então a estimativa é conservadora e usa a maior alíquota
    entre a da aprovação e a do pagamento. Aprovado em 2025 e pago em 2026: 17,5%."""
    result = estimate(jcp("0.10", approved=date(2025, 12, 15)), Decimal(1000))

    assert result is not None
    assert (result.gross.amount, result.withheld.amount) == (Decimal("100.00"), Decimal("17.50"))
    assert result.event.amount.amount == Decimal("82.50")


@pytest.mark.fiscal
def test_jcp_approved_and_paid_in_2025_withholds_15_percent() -> None:
    """Caso jcp-001, 4º anúncio: aprovado e pago em 2025, antes da LC 224/2025: 15%."""
    result = estimate(
        jcp("0.10", approved=date(2025, 6, 10), pay=date(2025, 7, 15), com=date(2025, 6, 20)),
        Decimal(1000),
    )

    assert result is not None
    assert (result.withheld.amount, result.event.amount.amount) == (
        Decimal("15.00"),
        Decimal("85.00"),
    )


@pytest.mark.fiscal
def test_jcp_without_approval_date_uses_the_payment_date() -> None:
    """Caso jcp-001, sem aprovação: vale a alíquota do pagamento (02/03/2026: 17,5%, LC
    224/2025)."""
    result = estimate(jcp("0.10", approved=None, pay=date(2026, 3, 2)), Decimal(1000))

    assert result is not None
    assert result.withheld.amount == Decimal("17.50")
    assert result.event.amount.amount == Decimal("82.50")


@pytest.mark.fiscal
def test_jcp_withholding_is_on_the_rounded_gross() -> None:
    """Caso jcp-001, 3º anúncio: 1.000 x R$ 0,0286028 = R$ 28,60 bruto (o crédito sai
    em centavos); IRRF 17,5% de R$ 28,60 = R$ 5,005, que vira R$ 5,00 (HALF_EVEN), e não
    os R$ 5,01 de 17,5% sobre os R$ 28,6028 sem arredondar."""
    result = estimate(jcp("0.0286028", approved=date(2026, 1, 20)), Decimal(1000))

    assert result is not None
    assert (result.gross.amount, result.withheld.amount) == (Decimal("28.60"), Decimal("5.00"))
    assert result.event.amount.amount == Decimal("23.60")


def test_dividends_have_no_withholding() -> None:
    dividend = Announcement(
        ticker="ITSA3",
        kind=IncomeKind.DIVIDEND,
        rate=Decimal("0.10"),
        com_date=date(2026, 2, 13),
        pay_date=date(2026, 3, 2),
        approved_on=date(2026, 1, 20),
        source_ref="BRITSAACNOR0|2026-02-13|2026-03-02|DIVIDENDO",
    )

    result = estimate(dividend, Decimal(1000))

    assert result is not None
    assert result.gross == result.event.amount == Money(Decimal("100.00"), BRL)
    assert result.withheld.amount == Decimal("0.00")


def test_fii_income_has_no_withholding() -> None:
    dividend = Announcement(
        ticker="HGLG11",
        kind=IncomeKind.FII_INCOME,
        rate=Decimal("1.17"),
        com_date=date(2026, 10, 30),
        pay_date=date(2026, 11, 16),
        approved_on=date(2026, 10, 30),
        source_ref="BRHGLGCTF004|2026-10-30|2026-11-16|RENDIMENTO",
    )

    result = estimate(dividend, Decimal(30))

    assert result is not None
    assert result.gross == result.event.amount == Money(Decimal("35.10"), BRL)
    assert result.withheld == Money(Decimal("0.00"), BRL)


@pytest.mark.parametrize("quantity", [Decimal(0), Decimal("0.001")])
def test_nothing_without_a_position_or_below_one_cent(quantity: Decimal) -> None:
    assert estimate(jcp("0.0242425", approved=date(2026, 1, 20)), quantity) is None


def test_each_real_income_covers_the_closest_announcement() -> None:
    """Dois JCPs pagos no mesmo dia e só um no arquivo: o outro segue estimado."""
    assert without_real([Decimal("20.00"), Decimal("50.00")], [Decimal("49.90")]) == [0]


def test_as_many_real_incomes_as_announcements_cover_all() -> None:
    assert without_real([Decimal("20.00"), None], [Decimal(1), Decimal(2)]) == []


def test_without_real_income_every_announcement_stays() -> None:
    assert without_real([Decimal("20.00"), None], []) == [0, 1]


@pytest.mark.fiscal
def test_one_approval_per_jcp_payment() -> None:
    """jcp-002: dois JCPs no mesmo pagamento ficam com a aprovação mais antiga se caem no
    mesmo ano; em anos diferentes não se sabe qual é qual e nada é guardado (vale o
    pagamento). Dividendo e anúncio sem aprovação não entram."""
    same_year = [jcp("0.01", approved=date(2026, 1, 20)), jcp("0.02", approved=date(2026, 1, 5))]
    two_years = [jcp("0.01", approved=date(2025, 12, 20)), jcp("0.02", approved=date(2026, 1, 5))]
    other = [
        jcp("0.01", approved=None, pay=date(2026, 6, 1)),
        Announcement(
            "ITSA4",
            IncomeKind.DIVIDEND,
            Decimal("0.1"),
            date(2026, 5, 1),
            date(2026, 5, 20),
            date(2026, 4, 1),
            "x",
        ),
    ]

    assert jcp_approvals(same_year) == [("ITSA4", date(2026, 3, 2), date(2026, 1, 5))]
    assert jcp_approvals(two_years) == []
    assert jcp_approvals(other) == []


def announced(
    kind: IncomeKind, com: date, pay: date = date(2022, 9, 30), ticker: str = "AESB3"
) -> Announcement:
    return Announcement(
        ticker=ticker,
        kind=kind,
        rate=Decimal("0.107445"),
        com_date=com,
        pay_date=pay,
        approved_on=None,
        source_ref=f"X|{com}|{pay}|{kind}",
    )


def test_an_imported_income_takes_the_com_date_of_its_announcement() -> None:
    """O extrato da B3 só traz o pagamento: a data com vem do anúncio do mesmo ativo,
    tipo e pagamento."""
    real = [RealIncome("a", "AESB3", IncomeKind.DIVIDEND, date(2022, 9, 30))]
    found = record_dates(real, [announced(IncomeKind.DIVIDEND, date(2022, 8, 9))])

    assert found == [("a", date(2022, 8, 9))]


def test_two_com_dates_for_the_same_payment_are_left_alone() -> None:
    real = [RealIncome("a", "AESB3", IncomeKind.DIVIDEND, date(2022, 9, 30))]
    found = record_dates(
        real,
        [
            announced(IncomeKind.DIVIDEND, date(2022, 8, 9)),
            announced(IncomeKind.DIVIDEND, date(2022, 8, 20)),
        ],
    )

    assert found == []


def test_the_kind_must_match_when_it_tells_the_announcements_apart() -> None:
    real = [RealIncome("a", "ITSA4", IncomeKind.JCP, date(2022, 9, 30))]
    found = record_dates(
        real,
        [
            announced(IncomeKind.DIVIDEND, date(2022, 8, 9), ticker="ITSA4"),
            announced(IncomeKind.JCP, date(2022, 8, 20), ticker="ITSA4"),
        ],
    )

    assert found == [("a", date(2022, 8, 20))]


def test_a_kind_named_differently_still_matches_a_single_com_date() -> None:
    """O extrato chama de "Rendimento" o que a B3 anuncia como dividendo (e vice-versa):
    com um único anúncio no pagamento, a data com vale."""
    real = [RealIncome("a", "AESB3", IncomeKind.FII_INCOME, date(2022, 9, 30))]

    assert record_dates(real, [announced(IncomeKind.DIVIDEND, date(2022, 8, 9))]) == [
        ("a", date(2022, 8, 9))
    ]


def test_another_asset_or_payment_never_lends_its_com_date() -> None:
    real = [RealIncome("a", "AESB3", IncomeKind.DIVIDEND, date(2022, 9, 30))]
    found = record_dates(
        real,
        [
            announced(IncomeKind.DIVIDEND, date(2022, 8, 9), ticker="AESB4"),
            announced(IncomeKind.DIVIDEND, date(2022, 8, 9), pay=date(2022, 10, 3)),
        ],
    )

    assert found == []
