"""O gasto acumulado contra o normal e a sobra do orçamento que passa de mês."""

from datetime import date
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.budget import carried_over
from carteira.domain.finance.pace import pace

D = Decimal


def test_pace_adds_up_day_by_day_and_stops_today() -> None:
    spent = [
        (date(2026, 9, 1), D("100")),
        (date(2026, 9, 30), D("50")),
        (date(2026, 10, 2), D("200")),
        (date(2026, 11, 1), D("80")),
        (date(2026, 11, 3), D("-30")),
        (date(2026, 11, 9), D("999")),
    ]
    found = pace(
        spent,
        YearMonth(2026, 11),
        [YearMonth(2026, 8), YearMonth(2026, 9), YearMonth(2026, 10)],
        date(2026, 11, 3),
    )
    # Agosto não teve gasto: não puxa o normal para baixo.
    assert found.months == 2
    assert [d.spent for d in found.days[:4]] == [D("80"), D("80"), D("50"), None]
    assert [found.days[i].normal for i in (0, 1, 29)] == [D("50.00"), D("150.00"), D("175.00")]


def test_a_shorter_month_repeats_its_last_day() -> None:
    spent = [(date(2027, 1, 1), D("10")), (date(2027, 2, 28), D("20"))]
    months = [YearMonth(2027, 1), YearMonth(2027, 2)]
    found = pace(spent, YearMonth(2027, 3), months, date(2027, 3, 1))
    assert (len(found.days), found.days[30].normal) == (31, D("15.00"))


def test_one_month_is_not_enough_for_a_normal() -> None:
    found = pace(
        [(date(2026, 10, 1), D("10"))],
        YearMonth(2026, 11),
        [YearMonth(2026, 10)],
        date(2026, 11, 1),
    )
    assert found.months == 0
    assert all(d.normal is None for d in found.days)


def test_the_leftover_adds_up_and_never_becomes_a_debt() -> None:
    assert carried_over([(D(100), D(60)), (D(100), D(120))]) == D(20)
    assert carried_over([(D(100), D(150)), (D(100), D(90))]) == D(10)
    assert carried_over([(D(100), D(-5))]) == D(100)  # estorno maior que o gasto
    assert carried_over([(D(100), D(0)), (None, D(0)), (D(100), D(70))]) == D(30)
    assert carried_over([]) == 0
