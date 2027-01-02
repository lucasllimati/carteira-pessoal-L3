"""Lançamentos recorrentes: o dia de cada mês, a agenda e o que já veio no extrato."""

import time
import uuid
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.recurring import (
    ARRIVED_TOLERANCE,
    MATCH_DAYS,
    Arrived,
    Dated,
    Pending,
    RecurringRule,
    Suggestion,
    match_arrived,
    match_posted,
    name_words,
    occurrence_date,
    suggest_amount,
)

BANK, OTHER = uuid.uuid4(), uuid.uuid4()


def month(text: str) -> YearMonth:
    return YearMonth.parse(text)


# --- O dia de cada mês ----------------------------------------------------------------


def test_the_chosen_day_is_used_when_the_month_has_it() -> None:
    assert occurrence_date(month("2026-11"), 5) == date(2026, 11, 5)
    assert occurrence_date(month("2026-12"), 31) == date(2026, 12, 31)


def test_a_short_month_uses_its_last_day() -> None:
    assert occurrence_date(month("2026-02"), 31) == date(2026, 2, 28)
    assert occurrence_date(month("2028-02"), 30) == date(2028, 2, 29)  # bissexto
    assert occurrence_date(month("2026-04"), 31) == date(2026, 4, 30)


# --- A agenda --------------------------------------------------------------------------


def test_monthly_from_the_start_month() -> None:
    rule = RecurringRule(day=5, every=1, start=month("2026-10"))

    assert rule.months(month("2026-08"), month("2027-01")) == [
        month("2026-10"),
        month("2026-11"),
        month("2026-12"),
        month("2027-01"),
    ]


def test_every_three_months_counts_from_the_start_not_from_the_window() -> None:
    rule = RecurringRule(day=10, every=3, start=month("2026-01"))

    assert rule.months(month("2026-02"), month("2026-12")) == [
        month("2026-04"),
        month("2026-07"),
        month("2026-10"),
    ]


def test_the_end_month_is_the_last_one_that_happens() -> None:
    rule = RecurringRule(day=1, every=1, start=month("2026-01"), end=month("2026-03"))

    assert rule.months(month("2026-01"), month("2026-12")) == [
        month("2026-01"),
        month("2026-02"),
        month("2026-03"),
    ]


def test_on_gives_the_date_only_in_months_of_the_schedule() -> None:
    rule = RecurringRule(day=31, every=2, start=month("2026-01"))

    assert rule.on(month("2026-01")) == date(2026, 1, 31)
    assert rule.on(month("2026-02")) is None
    assert rule.on(month("2026-03")) == date(2026, 3, 31)
    assert rule.on(month("2025-12")) is None  # antes de começar


@pytest.mark.parametrize(
    ("day", "every", "end"),
    [(0, 1, None), (32, 1, None), (5, 0, None), (5, 61, None), (5, 1, "2025-12")],
)
def test_an_invalid_rule_is_refused(day: int, every: int, end: str | None) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        RecurringRule(
            day=day,
            every=every,
            start=month("2026-01"),
            end=None if end is None else month(end),
        )


# --- O que já veio no extrato -----------------------------------------------------------


DUE = date(2026, 6, 10)


def pending(amount: str, account: uuid.UUID = BANK, name: str = "") -> Pending:
    return Pending(uuid.uuid4(), account, Decimal(amount), DUE, name_words(name))


def arrived(amount: str, account: uuid.UUID = BANK, name: str = "", day: int = 10) -> Arrived:
    on = date(2026, 6, day)
    return Arrived(uuid.uuid4(), account, Decimal(amount), on, name_words(name))


def test_the_name_leaves_out_what_the_bank_writes_around_it() -> None:
    assert name_words("Pix enviado - Energisa S/A 06/2026") == {"ENERGISA"}
    assert name_words("PAGAMENTO DE BOLETO EFETUADO") == frozenset()


def test_only_the_amount_is_not_enough_far_from_the_day() -> None:
    rent = pending("-2000.00", name="Aluguel")

    assert match_arrived([rent], [arrived("-2000.00", name="Loja de móveis", day=18)]) == {}
    near = arrived("-2000.00", name="Pix enviado - Imobiliária", day=17)
    assert match_arrived([rent], [near]) == {rent.key: near.key}


def test_the_same_name_counts_any_day_and_near_the_day_the_amount_may_change() -> None:
    light = pending("-200.00", name="Luz Energisa")

    late = arrived("-205.00", name="ENERGISA", day=28)
    assert match_arrived([light], [late]) == {light.key: late.key}
    higher = arrived("-290.00", name="ENERGISA", day=12)
    assert match_arrived([light], [higher]) == {light.key: higher.key}
    assert match_arrived([light], [arrived("-290.00", name="ENERGISA", day=28)]) == {}
    assert match_arrived([light], [arrived("-301.00", name="ENERGISA", day=12)]) == {}


def test_the_name_wins_over_a_closer_amount() -> None:
    light = pending("-200.00", name="Energisa")
    store, bill = arrived("-200.00", name="Mercado"), arrived("-215.00", name="Energisa")

    assert match_arrived([light], [store, bill]) == {light.key: bill.key}


def test_a_close_amount_in_the_same_account_and_direction_arrived() -> None:
    rent = pending("-2000.00")
    row = arrived("-2050.00")  # 2,5% a mais

    assert match_arrived([rent], [row]) == {rent.key: row.key}


def test_other_account_other_direction_or_far_amount_did_not_arrive() -> None:
    rent = pending("-2000.00")

    assert match_arrived([rent], [arrived("-2000.00", OTHER)]) == {}
    assert match_arrived([rent], [arrived("2000.00")]) == {}
    assert match_arrived([rent], [arrived("-2500.00")]) == {}  # 25% a mais


def test_the_tolerance_edge_is_ten_percent() -> None:
    salary = pending("5000.00")
    edge, beyond = arrived("4500.00"), arrived("4499.99")

    assert match_arrived([salary], [edge]) == {salary.key: edge.key}
    assert match_arrived([salary], [beyond]) == {}


def test_the_closest_amount_wins_and_each_row_realizes_only_one() -> None:
    first, second = pending("-100.00"), pending("-100.00")
    near, far = arrived("-100.00"), arrived("-108.00")

    result = match_arrived([first, second], [far, near])

    assert len(result) == 2
    assert set(result.values()) == {near.key, far.key}
    assert len(set(result.values())) == 2


def test_with_one_row_for_two_pending_only_one_is_realized() -> None:
    first, second = pending("-100.00"), pending("-100.00")
    row = arrived("-100.00")

    assert list(match_arrived([first, second], [row]).values()) == [row.key]


@given(
    st.lists(st.integers(min_value=-5000, max_value=5000).filter(bool), max_size=6),
    st.lists(st.integers(min_value=-5000, max_value=5000).filter(bool), max_size=6),
)
def test_a_row_is_never_used_twice(expected: list[int], rows: list[int]) -> None:
    waiting = [pending(f"{value}.00") for value in expected]
    seen = [arrived(f"{value}.00") for value in rows]

    result = match_arrived(waiting, seen)

    assert len(set(result.values())) == len(result)
    assert set(result) <= {item.key for item in waiting}
    assert set(result.values()) <= {row.key for row in seen}


def _reference(waiting: list[Pending], seen: list[Arrived]) -> dict[uuid.UUID, uuid.UUID]:
    """O pareamento direto (todos os pares, do mais perto ao mais longe), para comparar."""
    pairs = sorted(
        (abs(row.amount - item.amount), i, j)
        for i, item in enumerate(waiting)
        for j, row in enumerate(seen)
        if row.account_id == item.account_id
        and (row.amount > 0) == (item.amount > 0)
        and abs(row.amount - item.amount) <= abs(item.amount) * ARRIVED_TOLERANCE
    )
    matched: dict[uuid.UUID, uuid.UUID] = {}
    used: set[int] = set()
    for _, i, j in pairs:
        if waiting[i].key in matched or j in used:
            continue
        matched[waiting[i].key] = seen[j].key
        used.add(j)
    return matched


_AMOUNT = st.integers(min_value=-300, max_value=300).filter(bool)
_ACCOUNT = st.sampled_from([BANK, OTHER])


@given(
    st.lists(st.tuples(_AMOUNT, _ACCOUNT), max_size=8),
    st.lists(st.tuples(_AMOUNT, _ACCOUNT), max_size=14),
)
def test_the_fast_matching_gives_the_same_pairs_as_trying_them_all(
    expected: list[tuple[int, uuid.UUID]], rows: list[tuple[int, uuid.UUID]]
) -> None:
    waiting = [
        Pending(uuid.UUID(int=i + 1), account, Decimal(v), DUE)
        for i, (v, account) in enumerate(expected)
    ]
    seen = [
        Arrived(uuid.UUID(int=1000 + j), account, Decimal(v), DUE)
        for j, (v, account) in enumerate(rows)
    ]

    assert match_arrived(waiting, seen) == _reference(waiting, seen)


@settings(max_examples=400)
@example(expected=[100], rows=[110, 110])
@example(expected=[100, 100], rows=[110, 90, 110])
@given(
    st.lists(st.integers(90, 110), max_size=8),
    st.lists(st.integers(90, 110), max_size=14),
)
def test_the_fast_matching_in_a_narrow_range_full_of_ties_is_the_all_pairs_pairing(
    expected: list[int], rows: list[int]
) -> None:
    """Uma conta e valores quase iguais: muitos empates e vários modelos disputando as mesmas
    linhas, onde um atalho erraria o desempate pela posição."""
    waiting = [
        Pending(uuid.UUID(int=1 + i), BANK, Decimal(-v), DUE) for i, v in enumerate(expected)
    ]
    seen = [Arrived(uuid.UUID(int=1000 + j), BANK, Decimal(-v), DUE) for j, v in enumerate(rows)]

    assert match_arrived(waiting, seen) == _reference(waiting, seen)


def test_equal_rows_below_the_model_are_taken_by_position() -> None:
    first, second = arrived("-110.00"), arrived("-110.00")
    model = pending("-100.00")

    assert match_arrived([model], [first, second]) == {model.key: first.key}


def test_many_models_against_a_month_full_of_equal_amounts_stays_fast() -> None:
    """200 modelos e 20 mil lançamentos iguais (um extrato hostil): não monta 4 milhões de pares."""
    waiting = [pending("-100.00") for _ in range(200)]
    seen = [arrived("-100.00") for _ in range(20_000)]

    started = time.perf_counter()
    result = match_arrived(waiting, seen)
    elapsed = time.perf_counter() - started

    assert len(result) == 200
    assert len(set(result.values())) == 200
    assert elapsed < 5


# --- A linha do extrato que um recorrente já lançou -------------------------------------


def line(day: str, amount: str) -> Dated:
    return Dated(date.fromisoformat(day), Decimal(amount))


def test_a_statement_line_near_a_posted_recurring_entry_is_that_entry() -> None:
    posted = [line("2026-12-05", "-1500.00")]
    incoming = [line("2026-12-06", "-1500.00")]  # o banco debitou um dia depois

    assert match_posted(incoming, posted) == {0: 0}


def test_the_amount_may_differ_up_to_ten_percent_and_the_date_up_to_seven_days() -> None:
    posted = [line("2026-12-10", "-100.00")]

    assert match_posted([line("2026-12-10", "-110.00")], posted) == {0: 0}  # a borda de 10%
    assert match_posted([line("2026-12-10", "-110.01")], posted) == {}
    assert match_posted([line("2026-12-17", "-100.00")], posted) == {0: 0}  # a borda de 7 dias
    assert match_posted([line("2026-12-18", "-100.00")], posted) == {}
    assert match_posted([line("2026-12-03", "-100.00")], posted) == {0: 0}
    assert MATCH_DAYS == 7


def test_the_other_direction_or_a_far_amount_is_a_different_entry() -> None:
    posted = [line("2026-12-05", "-1500.00")]

    assert match_posted([line("2026-12-05", "1500.00")], posted) == {}  # estorno, não o aluguel
    assert match_posted([line("2026-12-05", "-300.00")], posted) == {}


def test_one_posted_entry_takes_only_the_closest_line() -> None:
    posted = [line("2026-12-05", "-1500.00")]
    incoming = [
        line("2026-12-08", "-1500.00"),
        line("2026-12-05", "-1510.00"),
        line("2026-12-05", "-1500.00"),
    ]

    # o valor igual e na data certa vence; as outras duas continuam sendo lançamentos novos
    assert match_posted(incoming, posted) == {2: 0}


def test_each_line_is_used_by_one_entry_only() -> None:
    posted = [line("2026-12-05", "-100.00"), line("2026-12-06", "-100.00")]
    incoming = [line("2026-12-05", "-100.00")]

    result = match_posted(incoming, posted)

    assert len(result) == 1
    assert result == {0: 0}  # a mais perto na data


def test_an_entry_already_covered_by_an_imported_line_does_not_take_another() -> None:
    """Se o extrato daquele lançamento já foi importado antes (e o lançamento à mão ficou
    em dobro), uma linha parecida que chega agora é outra coisa."""
    posted = [line("2026-12-05", "-1500.00")]
    settled = [line("2026-12-06", "-1500.00")]
    incoming = [line("2026-12-07", "-1490.00")]

    assert match_posted(incoming, posted, settled) == {}
    assert match_posted(incoming, posted) == {0: 0}  # sem o que já veio, seria o par


def test_nothing_to_match_gives_nothing() -> None:
    assert match_posted([], [line("2026-12-05", "-1.00")]) == {}
    assert match_posted([line("2026-12-05", "-1.00")], []) == {}


def _reference_posted(
    incoming: list[Dated], posted: list[Dated], settled: list[Dated]
) -> dict[int, int]:
    """O pareamento direto (todos os pares), para comparar com o rápido."""

    def near(row: Dated, entry: Dated) -> bool:
        return (
            (row.amount > 0) == (entry.amount > 0)
            and abs(row.amount - entry.amount) <= abs(entry.amount) * ARRIVED_TOLERANCE
            and abs((row.day - entry.day).days) <= MATCH_DAYS
        )

    open_entries = [j for j, entry in enumerate(posted) if not any(near(s, entry) for s in settled)]
    pairs = sorted(
        (abs(row.amount - posted[j].amount), abs((row.day - posted[j].day).days), j, i)
        for j in open_entries
        for i, row in enumerate(incoming)
        if near(row, posted[j])
    )
    matched: dict[int, int] = {}
    used: set[int] = set()
    for _, _, j, i in pairs:
        if i in matched or j in used:
            continue
        matched[i] = j
        used.add(j)
    return matched


_DAY = st.integers(min_value=0, max_value=20).map(lambda n: date(2026, 12, 1 + n))
_LINE = st.tuples(_DAY, st.integers(min_value=-200, max_value=200).filter(bool)).map(
    lambda t: Dated(t[0], Decimal(t[1]))
)


@given(st.lists(_LINE, max_size=10), st.lists(_LINE, max_size=6), st.lists(_LINE, max_size=4))
def test_the_fast_posted_matching_gives_the_same_pairs_as_trying_them_all(
    incoming: list[Dated], posted: list[Dated], settled: list[Dated]
) -> None:
    assert match_posted(incoming, posted, settled) == _reference_posted(incoming, posted, settled)


# Valores todos dentro dos 10% uns dos outros, em poucos dias: aqui os empates e o corte de
# candidatos por lançamento (`keep`) entram em jogo o tempo todo.
_NARROW_LINE = st.tuples(
    st.integers(min_value=0, max_value=5).map(lambda n: date(2026, 12, 8 + n)),
    st.integers(min_value=-110, max_value=-90),
).map(lambda t: Dated(t[0], Decimal(t[1])))


@given(
    st.lists(_NARROW_LINE, max_size=20),
    st.lists(_NARROW_LINE, max_size=8),
    st.lists(_NARROW_LINE, max_size=3),
)
def test_the_fast_posted_matching_agrees_when_almost_everything_is_a_tie(
    incoming: list[Dated], posted: list[Dated], settled: list[Dated]
) -> None:
    assert match_posted(incoming, posted, settled) == _reference_posted(incoming, posted, settled)


def test_many_entries_against_a_statement_full_of_equal_lines_stays_fast() -> None:
    posted = [line(f"2026-12-{1 + n % 28:02d}", "-100.00") for n in range(200)]
    incoming = [line("2026-12-15", "-100.00") for _ in range(20_000)]

    started = time.perf_counter()
    result = match_posted(incoming, posted)
    elapsed = time.perf_counter() - started

    assert len(result) == len(set(result.values()))
    assert elapsed < 5


def test_lines_of_the_other_direction_are_never_looked_at() -> None:
    # 400 lançamentos de recorrente na mesma janela contra 20 mil linhas de entrada: nenhuma
    # serve (sentido oposto), e o custo não pode ser o produto dos dois.
    posted = [line(f"2026-12-{1 + n % 14:02d}", "-100.00") for n in range(400)]
    incoming = [line(f"2026-12-{1 + n % 14:02d}", "100.00") for n in range(20_000)]

    started = time.perf_counter()
    result = match_posted(incoming, posted)
    elapsed = time.perf_counter() - started

    assert result == {}
    assert elapsed < 5


def test_a_huge_list_of_settled_lines_does_not_slow_the_matching() -> None:
    posted = [line(f"2026-12-{1 + n % 14:02d}", "-100.00") for n in range(400)]
    incoming = [line("2026-12-08", "-100.00") for _ in range(50)]
    settled = [line(f"2026-12-{1 + n % 14:02d}", "250.00") for n in range(50_000)]

    started = time.perf_counter()
    result = match_posted(incoming, posted, settled)
    elapsed = time.perf_counter() - started

    assert len(result) == 50  # as 50 linhas acham um lançamento cada
    assert elapsed < 5


def test_distinct_amounts_on_every_day_of_the_window_stay_bounded() -> None:
    # Linhas todas dentro dos 10% de todos os lançamentos, em todos os dias da janela.
    posted = [line("2026-12-10", "-100.00") for _ in range(200)]
    incoming = [
        line(f"2026-12-{3 + n % 15:02d}", f"-{95 + (n % 1000) / 100:.2f}") for n in range(20_000)
    ]

    started = time.perf_counter()
    result = match_posted(incoming, posted)
    elapsed = time.perf_counter() - started

    assert len(result) == 200
    assert len(set(result.values())) == 200
    assert elapsed < 5


# --- Valor sugerido para "outro valor" ---------------------------------------------------


def amounts(*values: str) -> list[Decimal]:
    return [Decimal(v) for v in values]


def test_the_suggestion_is_the_average_of_the_last_three_postings() -> None:
    # Do mais recente ao mais antigo; o quarto não entra.
    posted = amounts("-300.00", "-330.00", "-390.00", "-900.00")

    assert suggest_amount(Decimal("-250.00"), posted) == Suggestion(Decimal("-340.00"), 3)


def test_fewer_than_three_postings_average_what_there_is() -> None:
    assert suggest_amount(Decimal("-250.00"), amounts("-301.00", "-300.00")) == Suggestion(
        Decimal("-300.50"), 2
    )
    assert suggest_amount(Decimal("-250.00"), amounts("-310.00")) == Suggestion(
        Decimal("-310.00"), 1
    )


def test_no_postings_or_an_average_equal_to_the_model_suggest_nothing() -> None:
    assert suggest_amount(Decimal("-250.00"), []) is None
    assert suggest_amount(Decimal("-1500.00"), amounts("-1500.00", "-1500.00")) is None
    assert suggest_amount(Decimal("-250.00"), amounts("-200.00", "-300.00")) is None


def test_only_postings_in_the_models_direction_count() -> None:
    # Um lançamento editado para o outro sentido (ou zerado) não entra na média.
    posted = amounts("500.00", "-300.00", "0.00", "-320.00")

    assert suggest_amount(Decimal("-250.00"), posted) == Suggestion(Decimal("-310.00"), 2)
    assert suggest_amount(Decimal("-250.00"), amounts("500.00", "0.00")) is None
    assert suggest_amount(Decimal("5000.00"), amounts("5200.00", "-9.00")) == Suggestion(
        Decimal("5200.00"), 1
    )


def test_the_average_rounds_to_cents_half_even() -> None:
    # 10,01 + 10,00 + 10,00 = 30,01 / 3 = 10,00333...
    assert suggest_amount(Decimal("5.00"), amounts("10.01", "10.00", "10.00")) == Suggestion(
        Decimal("10.00"), 3
    )
    # 0,02 e 0,03 dão 0,025: o meio vai para o par, 0,02.
    assert suggest_amount(Decimal("1.00"), amounts("0.02", "0.03")) == Suggestion(
        Decimal("0.02"), 2
    )


@given(
    st.decimals(min_value="-100000", max_value="-0.01", places=2),
    st.lists(st.decimals(min_value="-100000", max_value="-0.01", places=2), min_size=1, max_size=8),
)
def test_the_suggestion_stays_between_the_postings_it_averages(
    model: Decimal, posted: list[Decimal]
) -> None:
    found = suggest_amount(model, posted)

    if found is not None:
        used = posted[: found.count]
        assert found.count == min(len(posted), 3)
        assert min(used) <= found.amount <= max(used)
        assert found.amount != model
