"""Estimado pelo histórico (ADR 0025): data com e qual estimado o valor real substitui."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_estimates import Estimate, com_date, covered
from carteira.domain.money import Currency, Money

FII = IncomeKind.FII_INCOME
DIVIDEND = IncomeKind.DIVIDEND


@pytest.mark.parametrize(
    ("ex_date", "expected"),
    [
        (date(2026, 12, 1), date(2026, 11, 30)),  # terça: a véspera
        (date(2026, 11, 2), date(2026, 10, 30)),  # segunda: a sexta
    ],
)
def test_com_date_is_the_weekday_before(ex_date: date, expected: date) -> None:
    assert com_date(ex_date) == expected


def real(pay: date, kind: IncomeKind = FII, ex: date | None = None) -> IncomeEvent:
    return IncomeEvent(pay, "HGLG11", kind, Money(Decimal(10), Currency.BRL), ex_date=ex)


MONTHLY = [
    Estimate("out", "HGLG11", date(2026, 9, 30)),
    Estimate("nov", "HGLG11", date(2026, 10, 30)),
    Estimate("dez", "HGLG11", date(2026, 11, 30)),
]


def test_without_the_com_date_the_last_one_before_the_payment_goes() -> None:
    assert covered(MONTHLY, [real(date(2026, 12, 14))]) == {"dez"}
    assert covered(MONTHLY, [real(date(2026, 11, 16)), real(date(2026, 12, 14))]) == {"nov", "dez"}


def test_the_com_date_decides_when_it_is_known() -> None:
    assert covered(MONTHLY, [real(date(2026, 12, 14), ex=date(2026, 10, 29))]) == {"nov"}
    assert covered(MONTHLY, [real(date(2026, 12, 14), ex=date(2026, 8, 3))]) == set()


def test_two_kinds_on_the_same_day_cover_one_estimate() -> None:
    quarterly = [
        Estimate("set", "HGLG11", date(2026, 9, 15)),
        Estimate("nov", "HGLG11", date(2026, 11, 13)),
    ]
    same_day = [real(date(2026, 12, 10), DIVIDEND), real(date(2026, 12, 10), IncomeKind.JCP)]
    assert covered(quarterly, same_day) == {"nov"}


def test_far_payments_and_other_tickers_cover_nothing() -> None:
    assert covered(MONTHLY[:1], [real(date(2026, 12, 14))]) == set()
    assert (
        covered([Estimate("x", "ITSA4", date(2026, 11, 30))], [real(date(2026, 12, 14))]) == set()
    )
