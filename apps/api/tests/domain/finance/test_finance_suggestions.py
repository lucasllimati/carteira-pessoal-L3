"""Sugestões pelo histórico (Finanças): gastos que voltam e regras para textos repetidos."""

import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.forecast import Planned, Recurrence
from carteira.domain.finance.rules import Rule
from carteira.domain.finance.suggestions import (
    Seen,
    recurring_expenses,
    rule_suggestions,
)

HOME, FUN, FOOD = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
ACCOUNT = uuid.uuid4()
NOW = YearMonth(2026, 12)


def seen(
    text: str,
    month: YearMonth,
    amount: str,
    category: uuid.UUID | None = None,
    *,
    manual: bool = False,
) -> Seen:
    return Seen(text, ACCOUNT, month, Decimal(amount), category, manual)


def monthly(text: str, amount: str, months: int, category: uuid.UUID | None = None) -> list[Seen]:
    return [seen(text, NOW.shift(-i), amount, category) for i in range(months)]


def test_a_charge_every_month_is_a_monthly_recurring_expense() -> None:
    entries = monthly("NETFLIX.COM", "-55.90", 4, FUN)

    [found] = recurring_expenses(entries, NOW, [])

    assert (found.pattern, found.every, found.amount, found.category_id) == (
        "NETFLIX.COM",
        1,
        Decimal("55.90"),
        FUN,
    )
    assert (found.last, found.next, found.count) == (NOW, NOW.shift(1), 4)


def test_numbers_that_change_do_not_split_the_group() -> None:
    entries = [seen(f"CONTA DE LUZ {i}2026", NOW.shift(-i), "-180.00", HOME) for i in range(3)]

    [found] = recurring_expenses(entries, NOW, [])

    assert found.pattern == "CONTA DE LUZ"


def test_every_two_months_and_yearly_are_found() -> None:
    gas = [seen("COMPANHIA DE GAS", NOW.shift(-2 * i), "-120.00", HOME) for i in range(3)]
    ipva = [seen("IPVA SP", NOW.shift(-12 * i - 1), "-1500.00") for i in range(2)]

    found = {f.pattern: f for f in recurring_expenses(gas + ipva, NOW, [])}

    assert (found["COMPANHIA DE GAS"].every, found["IPVA SP"].every) == (2, 12)
    assert found["IPVA SP"].next == NOW.shift(11)


def test_varying_amounts_and_irregular_months_are_not_suggested() -> None:
    market = [seen("MERCADO BOM", NOW.shift(-i), str(-100 - 80 * i)) for i in range(4)]
    random = [seen("LOJA X", NOW.shift(-m), "-50.00") for m in (0, 1, 5)]

    assert recurring_expenses(market + random, NOW, []) == []


def test_something_that_stopped_is_not_suggested() -> None:
    entries = [seen("ACADEMIA", NOW.shift(-i - 4), "-90.00") for i in range(4)]

    assert recurring_expenses(entries, NOW, []) == []


def test_income_is_not_a_recurring_expense() -> None:
    assert recurring_expenses(monthly("SALARIO", "5000.00", 4), NOW, []) == []


def test_what_a_forecast_already_covers_is_not_suggested_again() -> None:
    entries = monthly("NETFLIX.COM", "-55.90", 4, FUN)
    planned = [Planned(FUN, Decimal("55.90"), Recurrence(NOW.shift(-6), 1))]

    assert recurring_expenses(entries, NOW, planned) == []


def rule(pattern: str, category: uuid.UUID) -> Rule:
    return Rule(uuid.uuid4(), pattern, category, None, None, None, datetime(2026, 1, 1, tzinfo=UTC))


def test_a_text_categorized_by_hand_again_and_again_becomes_a_rule() -> None:
    entries = [seen(f"PADARIA PAO QUENTE {i}", NOW, "-12.00", FOOD, manual=True) for i in range(3)]

    [found] = rule_suggestions(entries, [])

    assert (found.pattern, found.category_id, found.count) == ("PADARIA PAO QUENTE", FOOD, 3)


def test_uncategorized_repeats_are_suggested_without_a_category() -> None:
    entries = [seen("UBER TRIP", NOW.shift(-i), "-20.00") for i in range(4)]

    [found] = rule_suggestions(entries, [])

    assert (found.pattern, found.category_id, found.count) == ("UBER TRIP", None, 4)


def test_texts_a_rule_already_catches_or_with_mixed_choices_are_left_out() -> None:
    caught = [seen("UBER TRIP", NOW, "-20.00") for _ in range(3)]
    mixed = [
        seen("PIX ENVIADO", NOW, "-10.00", FOOD, manual=True),
        seen("PIX ENVIADO", NOW, "-10.00", FUN, manual=True),
        seen("PIX ENVIADO", NOW, "-10.00", HOME, manual=True),
    ]

    assert rule_suggestions(caught + mixed, [rule("UBER", FUN)]) == []


def test_many_entries_against_many_rules_stay_fast() -> None:
    entries = [seen(f"LOJA {i % 400} COMPRA", NOW, "-10.00") for i in range(20_000)]
    rules = [rule(f"NUNCA CASA {i}", FOOD) for i in range(500)]

    started = time.perf_counter()
    found = rule_suggestions(entries, rules)

    assert len(found) == 1  # "LOJA COMPRA": os números saem do texto
    assert time.perf_counter() - started < 2
