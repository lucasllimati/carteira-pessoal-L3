"""As causas prováveis de uma diferença entre o saldo do app e o do banco."""

import uuid
from datetime import date
from decimal import Decimal

from carteira.domain.finance.balance_check import MAX_CAUSES, Cause, CauseKind, Entry, causes

START, END = date(2026, 11, 1), date(2026, 11, 30)


def entry(day: int, amount: str, *, by_hand: bool = False) -> Entry:
    return Entry(uuid.uuid4(), date(2026, 11, day), Decimal(amount), by_hand)


def find(
    difference: str,
    entries: list[Entry],
    elsewhere: list[Entry] | None = None,
    *,
    imported: bool = False,
    opening_checked: bool = True,
) -> list[Cause]:
    return causes(
        Decimal(difference),
        entries,
        elsewhere or [],
        start=START,
        end=END,
        imported=imported,
        opening_checked=opening_checked,
    )


def test_no_difference_has_no_cause() -> None:
    assert find("0.00", [entry(1, "10"), entry(1, "10", by_hand=True)], opening_checked=False) == []


def test_the_same_money_typed_and_imported_explains_the_extra() -> None:
    typed, bank = entry(10, "350.00", by_hand=True), entry(12, "350.00")
    [cause] = find("350.00", [typed, bank])
    assert (cause.kind, cause.explains) == (CauseKind.DUPLICATE, True)
    assert cause.entries == (typed.id, bank.id)


def test_a_duplicate_that_is_not_the_whole_difference_still_shows() -> None:
    [cause] = find("350.00", [entry(10, "-20.00", by_hand=True), entry(10, "-20.00")])
    assert (cause.kind, cause.explains) == (CauseKind.DUPLICATE, False)


def test_two_equal_bank_lines_are_normal_unless_they_explain() -> None:
    fares = [entry(10, "-5.00"), entry(10, "-5.00")]
    assert find("350.00", fares) == []
    assert find("-5.00", fares)[0].kind is CauseKind.DUPLICATE


def test_far_apart_is_not_a_duplicate() -> None:
    assert find("9.00", [entry(1, "350.00", by_hand=True), entry(5, "350.00")]) == []


def test_three_equal_make_one_pair_not_two() -> None:
    three = [entry(10, "7.00", by_hand=True), entry(11, "7.00"), entry(12, "7.00", by_hand=True)]
    assert [c.kind for c in find("99.00", three)] == [CauseKind.DUPLICATE]


def test_wrong_sign_is_half_of_the_difference() -> None:
    wrong = entry(10, "50.00", by_hand=True)
    [cause] = find("100.00", [wrong])
    assert (cause.kind, cause.entries, cause.explains) == (CauseKind.WRONG_SIGN, (wrong.id,), True)


def test_typed_alone_but_a_bank_line_never() -> None:
    typed = entry(10, "80.00", by_hand=True)
    assert [c.kind for c in find("80.00", [typed])] == [CauseKind.ONLY_BY_HAND]
    assert find("80.00", [entry(10, "80.00")]) == []


def test_the_other_side_of_a_transfer() -> None:
    # Sobra 200 aqui: a saída que falta entrou na outra conta.
    came_in = entry(10, "200.00")
    [cause] = find("200.00", [], [came_in, entry(10, "-200.00")])
    assert (cause.kind, cause.entries) == (CauseKind.OTHER_SIDE, (came_in.id,))


def test_quiet_days_only_matter_with_a_statement() -> None:
    entries = [entry(1, "1.00"), entry(5, "2.00"), entry(20, "3.00"), entry(30, "4.00")]
    [gap] = find("77.00", entries, imported=True)
    assert (gap.kind, gap.start, gap.end) == (CauseKind.GAP, date(2026, 11, 6), date(2026, 11, 19))
    assert find("77.00", entries) == []


def test_an_empty_period_is_one_whole_gap() -> None:
    [gap] = find("77.00", [], imported=True)
    assert (gap.start, gap.end) == (START, END)


def test_what_explains_comes_first_and_the_opening_is_never_cut() -> None:
    pairs = [
        e
        for i in range(8)
        for e in (entry(10, f"-{i + 1}.00", by_hand=True), entry(10, f"-{i + 1}.00"))
    ]
    found = find("60.00", [*pairs, entry(3, "60.00", by_hand=True)], opening_checked=False)
    assert len(found) == MAX_CAUSES
    assert found[0].kind is CauseKind.ONLY_BY_HAND
    assert found[-1].kind is CauseKind.OPENING
