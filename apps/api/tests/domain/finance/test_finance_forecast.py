"""Previsão de gastos (Finanças F3b): recorrência, realizado x previsto e projeção."""

import itertools
import time
import uuid
from decimal import Decimal

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.forecast import (
    Expected,
    MonthLeft,
    Planned,
    Recurrence,
    Spending,
    cover,
    first_negative,
    left_this_month,
    match_realized,
    occurrences,
    project,
    project_balance,
)

FOOD, CAR, HOME = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
JAN, FEB, MAR, DEC = YearMonth(2027, 1), YearMonth(2027, 2), YearMonth(2027, 3), YearMonth(2026, 12)


def test_monthly_repeats_every_month_from_the_anchor() -> None:
    rent = Recurrence(start=FEB, every=1)

    assert occurrences(rent, DEC, MAR) == [FEB, MAR]


def test_every_two_months_skips_the_months_in_between() -> None:
    gas = Recurrence(start=DEC, every=2)

    assert occurrences(gas, DEC, YearMonth(2027, 6)) == [
        DEC,
        FEB,
        YearMonth(2027, 4),
        YearMonth(2027, 6),
    ]


def test_yearly_happens_in_the_same_month_each_year_even_before_the_window() -> None:
    ipva = Recurrence(start=YearMonth(2020, 1), every=12)

    assert occurrences(ipva, DEC, YearMonth(2027, 12)) == [JAN]


def test_once_happens_only_in_its_month() -> None:
    school = Recurrence(start=FEB, every=None)

    assert occurrences(school, DEC, YearMonth(2027, 12)) == [FEB]
    assert occurrences(school, MAR, YearMonth(2027, 12)) == []


def test_the_end_month_is_the_last_one() -> None:
    gym = Recurrence(start=DEC, every=1, end=FEB)

    assert occurrences(gym, DEC, YearMonth(2027, 12)) == [DEC, JAN, FEB]


def test_a_bad_interval_is_refused() -> None:
    with pytest.raises(ValueError, match="every"):
        Recurrence(start=JAN, every=61)
    with pytest.raises(ValueError, match="end before start"):
        Recurrence(start=JAN, every=1, end=DEC)


@given(
    st.integers(min_value=0, max_value=200),
    st.integers(min_value=1, max_value=60),
    st.integers(min_value=0, max_value=200),
)
def test_occurrences_are_spaced_by_the_interval(start: int, every: int, first: int) -> None:
    base = YearMonth(2000, 1)
    found = occurrences(
        Recurrence(start=base.shift(start), every=every), base.shift(first), base.shift(first + 120)
    )

    gaps = {(b.year * 12 + b.month) - (a.year * 12 + a.month) for a, b in itertools.pairwise(found)}
    assert gaps <= {every}
    assert all(
        m.year * 12 + m.month >= base.shift(start).year * 12 + base.shift(start).month
        for m in found
    )


def test_a_spending_within_30_percent_in_the_category_realizes_the_forecast() -> None:
    gas, rent = uuid.uuid4(), uuid.uuid4()
    paid_gas, other = uuid.uuid4(), uuid.uuid4()

    matched = match_realized(
        [Expected(gas, HOME, Decimal("100.00")), Expected(rent, HOME, Decimal("2000.00"))],
        [Spending(paid_gas, HOME, Decimal("128.00")), Spending(other, FOOD, Decimal("2000.00"))],
    )

    assert matched == {gas: paid_gas}


def test_one_spending_realizes_only_one_forecast_and_the_closest_wins() -> None:
    first, second = uuid.uuid4(), uuid.uuid4()
    near, far = uuid.uuid4(), uuid.uuid4()

    matched = match_realized(
        [Expected(first, CAR, Decimal("100.00")), Expected(second, CAR, Decimal("100.00"))],
        [Spending(far, CAR, Decimal("125.00")), Spending(near, CAR, Decimal("101.00"))],
    )

    assert matched == {first: near, second: far}


def test_more_than_30_percent_away_stays_open() -> None:
    item = uuid.uuid4()

    assert (
        match_realized(
            [Expected(item, CAR, Decimal("100.00"))],
            [Spending(uuid.uuid4(), CAR, Decimal("130.01"))],
        )
        == {}
    )


def test_the_projection_sums_forecasts_and_installments_per_month_and_category() -> None:
    planned = [
        Planned(FOOD, Decimal("800.00"), Recurrence(start=DEC, every=1)),
        Planned(CAR, Decimal("1500.00"), Recurrence(start=JAN, every=12)),
    ]
    installments = [
        (JAN, HOME, Decimal("250.00")),
        (JAN, HOME, Decimal("50.00")),
        (YearMonth(2030, 1), HOME, Decimal(1)),
    ]

    months = project([DEC, JAN], planned, installments)

    assert [(m.month, m.forecast, m.installments) for m in months] == [
        (DEC, Decimal("800.00"), Decimal(0)),
        (JAN, Decimal("2300.00"), Decimal("300.00")),
    ]
    assert months[1].by_category == {
        FOOD: (Decimal("800.00"), Decimal(0), Decimal(0)),
        CAR: (Decimal("1500.00"), Decimal(0), Decimal(0)),
        HOME: (Decimal(0), Decimal("300.00"), Decimal(0)),
    }


def left(received: str, spent: str, pending: str = "0") -> MonthLeft:
    """O que falta num mês de receita média 5000 e gasto médio 4000."""
    return left_this_month(
        income=Decimal("5000.00"),
        expense=Decimal("4000.00"),
        received=Decimal(received),
        spent=Decimal(spent),
        pending=Decimal(pending),
    )


def test_nothing_happened_yet_so_the_whole_month_is_missing() -> None:
    assert left("0", "0") == MonthLeft(Decimal("5000.00"), Decimal("4000.00"))


def test_what_already_came_in_and_went_out_is_not_expected_again() -> None:
    assert left("5000.00", "2500.00") == MonthLeft(Decimal(0), Decimal("1500.00"))


def test_past_the_averages_nothing_is_missing() -> None:
    assert left("7000.00", "4500.00") == MonthLeft(Decimal(0), Decimal(0))


def test_what_is_known_to_come_weighs_more_than_what_is_missing_to_the_average() -> None:
    # Já gastou acima da média, mas o aluguel de 1500 ainda não saiu.
    assert left("5000.00", "4500.00", pending="1500.00").expense == Decimal("1500.00")
    # Faltam 3000 para a média, mais que os 1500 já conhecidos.
    assert left("0", "1000.00", pending="1500.00").expense == Decimal("3000.00")


def test_refunds_above_the_spending_do_not_make_the_month_look_worse() -> None:
    assert left("0", "-300.00").expense == Decimal("4000.00")


def test_the_balance_starts_with_what_is_missing_and_then_walks_month_by_month() -> None:
    balances = project_balance(
        Decimal("1000.00"),
        left=MonthLeft(Decimal("5000.00"), Decimal("4000.00")),
        income=Decimal("5000.00"),
        expense=Decimal("4000.00"),
        committed=[Decimal("6500.00"), Decimal(0)],
    )

    # mês 1: +5000 - 4000 (o que falta); mês 2: +5000 - 6500 (o previsto passa a média).
    assert balances == [Decimal("2000.00"), Decimal("500.00"), Decimal("1500.00")]


def test_the_first_month_without_money_is_found() -> None:
    balances = project_balance(
        Decimal("100.00"),
        left=MonthLeft(Decimal(0), Decimal("60.00")),
        income=Decimal(0),
        expense=Decimal("60.00"),
        committed=[Decimal(0)] * 2,
    )

    assert balances == [Decimal("40.00"), Decimal("-20.00"), Decimal("-80.00")]
    assert first_negative(balances) == 1
    assert first_negative([Decimal(1)]) is None


def test_the_projection_adds_the_recurring_expenses_in_their_own_column() -> None:
    planned = [Planned(FOOD, Decimal("800.00"), Recurrence(start=DEC, every=1))]
    recurring = [
        (DEC, HOME, Decimal("1500.00")),
        (JAN, HOME, Decimal("1500.00")),
        (JAN, None, Decimal("90.00")),
        (YearMonth(2030, 1), HOME, Decimal(1)),
    ]

    months = project([DEC, JAN], planned, [], recurring)

    assert [(m.month, m.forecast, m.installments, m.recurring) for m in months] == [
        (DEC, Decimal("800.00"), Decimal(0), Decimal("1500.00")),
        (JAN, Decimal("800.00"), Decimal(0), Decimal("1590.00")),
    ]
    assert months[1].by_category == {
        FOOD: (Decimal("800.00"), Decimal(0), Decimal(0)),
        HOME: (Decimal(0), Decimal(0), Decimal("1500.00")),
        None: (Decimal(0), Decimal(0), Decimal("90.00")),
    }


def test_a_forecast_a_recurring_entry_covers_is_not_counted_in_that_month_only() -> None:
    rent = uuid.uuid4()
    planned = [Planned(HOME, Decimal("1500.00"), Recurrence(start=DEC, every=1), key=rent)]

    months = project(
        [DEC, JAN],
        planned,
        [],
        [(DEC, HOME, Decimal("1480.00"))],
        covered={(rent, DEC)},
    )

    # Dezembro conta só o recorrente; janeiro, sem recorrente, volta a contar a previsão.
    assert [(m.forecast, m.recurring) for m in months] == [
        (Decimal(0), Decimal("1480.00")),
        (Decimal("1500.00"), Decimal(0)),
    ]


def test_a_covered_mark_without_a_key_changes_nothing() -> None:
    planned = [Planned(HOME, Decimal("100.00"), Recurrence(start=DEC, every=1))]

    months = project([DEC], planned, [], [], covered={(uuid.uuid4(), DEC)})

    assert months[0].forecast == Decimal("100.00")


def test_a_recurring_entry_covers_a_forecast_of_the_same_category_within_30_percent() -> None:
    rent, entry = uuid.uuid4(), uuid.uuid4()

    assert cover(
        [Expected(rent, HOME, Decimal("1500.00"))], [Spending(entry, HOME, Decimal("1950.00"))]
    ) == {rent: entry}


def test_another_category_or_more_than_30_percent_away_is_not_covered() -> None:
    rent = uuid.uuid4()
    expected = [Expected(rent, HOME, Decimal("1000.00"))]

    assert cover(expected, [Spending(uuid.uuid4(), FOOD, Decimal("1000.00"))]) == {}
    assert cover(expected, [Spending(uuid.uuid4(), HOME, Decimal("1300.01"))]) == {}
    assert cover([], [Spending(uuid.uuid4(), HOME, Decimal("1.00"))]) == {}


def test_one_recurring_entry_covers_one_forecast_and_the_closest_wins() -> None:
    near_forecast, far_forecast, entry = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    covered = cover(
        [
            Expected(far_forecast, HOME, Decimal("1200.00")),
            Expected(near_forecast, HOME, Decimal("1490.00")),
        ],
        [Spending(entry, HOME, Decimal("1500.00"))],
    )

    assert covered == {near_forecast: entry}


@given(
    st.lists(st.tuples(st.integers(0, 2), st.integers(1, 3000)), min_size=0, max_size=8),
    st.lists(st.tuples(st.integers(0, 2), st.integers(1, 3000)), min_size=0, max_size=8),
)
def test_cover_is_the_all_pairs_pairing(
    forecasts: list[tuple[int, int]], entries: list[tuple[int, int]]
) -> None:
    categories = [FOOD, CAR, HOME]
    expected = [Expected(uuid.uuid4(), categories[c], Decimal(a)) for c, a in forecasts]
    spent = [Spending(uuid.uuid4(), categories[c], Decimal(a)) for c, a in entries]

    assert cover(expected, spent) == all_pairs(expected, spent)


def all_pairs(expected: list[Expected], spent: list[Spending]) -> dict[uuid.UUID, uuid.UUID]:
    """A regra escrita do jeito mais simples (todos os pares, os mais próximos primeiro): a
    referência contra a qual `match_realized` é conferido."""
    pairs = sorted(
        (abs(s.amount - e.amount), i, j)
        for i, e in enumerate(expected)
        for j, s in enumerate(spent)
        if s.category_id == e.category_id and abs(s.amount - e.amount) <= e.amount * Decimal("0.30")
    )
    matched: dict[uuid.UUID, uuid.UUID] = {}
    used: set[int] = set()
    for _, i, j in pairs:
        if expected[i].key in matched or j in used:
            continue
        matched[expected[i].key] = spent[j].key
        used.add(j)
    return matched


@given(
    st.lists(st.tuples(st.integers(0, 2), st.integers(1, 300)), min_size=0, max_size=12),
    st.lists(st.tuples(st.integers(0, 2), st.integers(1, 300)), min_size=0, max_size=30),
)
def test_match_realized_is_the_all_pairs_pairing_just_cheaper(
    forecasts: list[tuple[int, int]], spendings: list[tuple[int, int]]
) -> None:
    categories = [FOOD, CAR, HOME]
    expected = [Expected(uuid.uuid4(), categories[c], Decimal(a)) for c, a in forecasts]
    spent = [Spending(uuid.uuid4(), categories[c], Decimal(a)) for c, a in spendings]

    assert match_realized(expected, spent) == all_pairs(expected, spent)


@settings(max_examples=400)
@example(forecasts=[100], spendings=[90, 90])
@example(forecasts=[100, 100], spendings=[90, 110, 90])
@given(
    st.lists(st.integers(90, 110), min_size=0, max_size=8),
    st.lists(st.integers(90, 110), min_size=0, max_size=14),
)
def test_match_realized_in_a_narrow_range_full_of_ties_is_the_all_pairs_pairing(
    forecasts: list[int], spendings: list[int]
) -> None:
    """Uma categoria e valores quase iguais: muitos empates e várias previsões disputando os
    mesmos gastos, que é onde um atalho erraria."""
    expected = [Expected(uuid.UUID(int=1 + i), HOME, Decimal(a)) for i, a in enumerate(forecasts)]
    spent = [Spending(uuid.UUID(int=1000 + j), HOME, Decimal(a)) for j, a in enumerate(spendings)]

    assert match_realized(expected, spent) == all_pairs(expected, spent)


def test_equal_spendings_below_the_forecast_are_taken_by_position() -> None:
    """Dois gastos de R$ 90,00 para uma previsão de R$ 100,00: vence o primeiro, como em todos os
    pares (e não o último, que é o que andar de baixo para cima acharia primeiro)."""
    first, second = uuid.uuid4(), uuid.uuid4()
    forecast = uuid.uuid4()
    spent = [Spending(first, HOME, Decimal("90.00")), Spending(second, HOME, Decimal("90.00"))]

    assert match_realized([Expected(forecast, HOME, Decimal("100.00"))], spent) == {forecast: first}


def test_two_forecasts_sharing_spendings_on_both_sides_are_paired_like_all_pairs() -> None:
    """R$ 90 (j0), R$ 110 (j1), R$ 90 (j2) para duas previsões de R$ 100: a primeira fica com o
    primeiro gasto (j0) e a segunda com o seguinte mais perto (j1)."""
    keys = [uuid.uuid4() for _ in range(3)]
    forecasts = [uuid.uuid4(), uuid.uuid4()]
    spent = [
        Spending(keys[0], HOME, Decimal("90.00")),
        Spending(keys[1], HOME, Decimal("110.00")),
        Spending(keys[2], HOME, Decimal("90.00")),
    ]
    expected = [Expected(f, HOME, Decimal("100.00")) for f in forecasts]

    assert match_realized(expected, spent) == {forecasts[0]: keys[0], forecasts[1]: keys[1]}


def test_match_realized_breaks_ties_by_position_like_the_all_pairs_rule() -> None:
    """Gastos do mesmo valor (e a mesma distância dos dois lados): vence o que veio antes."""
    first, second, third = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    forecast = uuid.uuid4()
    spent = [
        Spending(first, HOME, Decimal("110.00")),
        Spending(second, HOME, Decimal("90.00")),
        Spending(third, HOME, Decimal("110.00")),
    ]

    assert match_realized([Expected(forecast, HOME, Decimal("100.00"))], spent) == {forecast: first}


def test_match_realized_stays_fast_with_the_most_spendings_a_month_can_have() -> None:
    """Caso hostil: 500 previsões (o teto) contra 50 mil gastos parecidos da mesma categoria no
    mês. Com todos os pares seriam 25 milhões de tuplas (gigabytes); só os vizinhos mais
    próximos de cada previsão custam alguns segundos no pior caso. O limite só pega a volta
    aos todos os pares."""
    expected = [Expected(uuid.uuid4(), HOME, Decimal(1000 + i % 300)) for i in range(500)]
    spent = [Spending(uuid.uuid4(), HOME, Decimal(700 + i % 600)) for i in range(50_000)]

    started = time.monotonic()
    matched = match_realized(expected, spent)
    elapsed = time.monotonic() - started

    assert len(matched) == 500  # há gasto de sobra: toda previsão é realizada
    assert len(set(matched.values())) == 500  # um gasto para cada uma
    assert elapsed < 5


@pytest.mark.parametrize("amount", [900, 1000, 1100], ids=["below", "on_target", "above"])
def test_match_realized_with_every_spending_equal_stays_fast(amount: int) -> None:
    """50 mil gastos do mesmo valor, abaixo, no alvo ou acima das previsões: um empate gigante
    que andar item por item (ou varrer o grupo todo) pagaria caro."""
    expected = [Expected(uuid.UUID(int=1 + i), HOME, Decimal(1000)) for i in range(500)]
    spent = [Spending(uuid.UUID(int=1000 + j), HOME, Decimal(amount)) for j in range(50_000)]

    started = time.monotonic()
    matched = match_realized(expected, spent)
    elapsed = time.monotonic() - started

    # Empate: as primeiras 500 posições, na ordem das previsões.
    assert list(matched.values()) == [uuid.UUID(int=1000 + j) for j in range(500)]
    assert elapsed < 5


def test_match_realized_with_many_repeated_amounts_is_the_all_pairs_pairing() -> None:
    """40 previsões contra 400 gastos de poucos valores distintos (muitos empates): igual à regra
    de todos os pares, que nessa escala ainda cabe em memória."""
    expected = [Expected(uuid.UUID(int=1 + i), HOME, Decimal(95 + i % 11)) for i in range(40)]
    spent = [Spending(uuid.UUID(int=1000 + j), HOME, Decimal(80 + j % 41)) for j in range(400)]

    assert match_realized(expected, spent) == all_pairs(expected, spent)


def test_cover_stays_fast_in_the_worst_case_the_limits_allow() -> None:
    """Caso hostil: 500 previsões (o teto) e 200 recorrentes (o teto), todos na mesma categoria e
    com valores parecidos, em cada um dos 12 meses da projeção. Mede cerca de 1,5 s no total; o
    limite folgado só pega uma volta ao custo sem teto."""
    expected = [Expected(uuid.uuid4(), HOME, Decimal(1000 + i % 300)) for i in range(500)]
    spent = [Spending(uuid.uuid4(), HOME, Decimal(1000 + i % 300)) for i in range(200)]

    started = time.monotonic()
    for _ in range(12):
        covered = cover(expected, spent)
    elapsed = time.monotonic() - started

    assert len(covered) == 200  # um para um: cada recorrente cobre uma previsão
    assert elapsed < 8
