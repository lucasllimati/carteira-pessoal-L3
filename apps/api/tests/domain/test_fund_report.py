"""Vacância ponderada pela área, corte do número duvidoso e histórico do P/VP."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.portfolio.fund_report import (
    Building,
    FundReport,
    MonthlyBook,
    average_price_to_book,
    book_change,
    price_to_book_history,
    split_ratio,
    usual_month,
    weighted_vacancy,
)

DAY = date(2026, 9, 30)


def building(area: str, vacancy: str | None) -> Building:
    return Building(Decimal(area), None if vacancy is None else Decimal(vacancy))


def test_big_buildings_weigh_more() -> None:
    found = weighted_vacancy(DAY, [building("900", "0"), building("100", "0.5")])

    assert found is not None
    assert (found.percent, found.buildings, found.doubtful) == (Decimal("5.00"), 2, False)


def test_the_occupancy_typed_as_vacancy_is_doubtful() -> None:
    found = weighted_vacancy(DAY, [building("100", "1"), building("100", "0.9")])

    assert found is not None
    assert found.percent == Decimal("95.00")
    assert found.doubtful
    half = weighted_vacancy(DAY, [building("100", "0.5")])
    assert half is not None
    assert not half.doubtful


def test_no_area_no_building_or_a_gap_is_unknown() -> None:
    assert weighted_vacancy(DAY, []) is None
    assert weighted_vacancy(DAY, [building("0", "0")]) is None
    assert weighted_vacancy(DAY, [building("10", "0"), building("10", None)]) is None


def book(month: int, value: str, worth: str | None = "1000") -> MonthlyBook:
    return MonthlyBook(
        date(2026, month, 1), Decimal(value), None if worth is None else Decimal(worth), 10
    )


@pytest.mark.parametrize(
    ("older", "newer", "ratio"),
    [
        (book(1, "100"), book(2, "10.1"), Decimal(10)),  # desdobramento de 1 para 10
        (book(1, "10"), book(2, "99"), Decimal(1) / 10),  # grupamento de 10 para 1
        (book(1, "100"), book(2, "80"), Decimal(1)),  # caiu de verdade
        (book(1, "100"), book(2, "40"), Decimal(1)),  # 2,5 não é desdobramento
        (book(1, "100", "1000"), book(2, "50", "500"), Decimal(1)),  # o fundo encolheu
        (book(1, "100", None), book(2, "10"), Decimal(1)),
    ],
)
def test_a_split_is_a_whole_ratio_with_the_same_net_worth(
    older: MonthlyBook, newer: MonthlyBook, ratio: Decimal
) -> None:
    assert split_ratio(older, newer) == ratio


def test_months_before_a_split_come_in_todays_units() -> None:
    books = [book(1, "100"), book(2, "10"), book(3, "10")]
    closes = {date(2026, 1, 1): Decimal(90), date(2026, 3, 1): Decimal(11)}

    months = price_to_book_history(books, closes)

    assert [(m.book_value, m.price, m.price_to_book) for m in months] == [
        (Decimal(10), Decimal(9), Decimal("0.900")),
        (Decimal(10), None, None),
        (Decimal(10), Decimal(11), Decimal("1.100")),
    ]
    assert average_price_to_book(months) == Decimal("1.000")


def test_a_price_of_another_unit_is_left_out() -> None:
    months = price_to_book_history([book(1, "100")], {date(2026, 1, 1): Decimal(5)})

    assert (months[0].price, months[0].price_to_book) == (None, None)
    assert average_price_to_book(months) is None
    assert price_to_book_history([], {}) == []


def test_book_change_compares_the_same_month_a_year_before_in_todays_units() -> None:
    older = MonthlyBook(date(2025, 2, 1), Decimal(100), Decimal(1000), 10)
    months = price_to_book_history([older, book(1, "10.2"), book(2, "10.5")], {})

    assert book_change(months) == Decimal("5.00")  # 100 virou 10 no desdobramento
    assert book_change(months[1:]) is None
    assert book_change([]) is None


def test_the_usual_month_is_what_most_funds_already_sent() -> None:
    def sent(month: int) -> FundReport:
        return FundReport(date(2026, month, 1), Decimal(10), None, None)

    assert usual_month([sent(10), sent(11), sent(11), sent(12)]) == date(2026, 11, 1)
    assert usual_month([sent(10), sent(11)]) == date(2026, 11, 1)  # empate: o mais novo
    assert usual_month([]) is None
