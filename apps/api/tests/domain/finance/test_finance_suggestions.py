"""Sugestões pelo histórico (Finanças): gastos que voltam e regras para textos repetidos."""

import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.forecast import Planned, Recurrence
from carteira.domain.finance.rules import Rule
from carteira.domain.finance.suggestions import (
    Fixed,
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
    day: int = 1,
    account: uuid.UUID = ACCOUNT,
) -> Seen:
    return Seen(text, account, month, Decimal(amount), category, manual, day)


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


def test_the_account_is_the_one_of_the_latest_charge_not_the_most_frequent() -> None:
    old, new = uuid.uuid4(), uuid.uuid4()
    entries = [
        seen("INTERNET FIBRA", NOW, "-100.00", HOME, day=5, account=new),
        seen("INTERNET FIBRA", NOW.shift(-2), "-100.00", HOME, day=5, account=old),
        seen("INTERNET FIBRA", NOW.shift(-3), "-100.00", HOME, day=5, account=old),
        seen("INTERNET FIBRA", NOW.shift(-1), "-100.00", HOME, day=5, account=old),
    ]  # fora de ordem de propósito: vale o mês mais recente, não a última linha lida

    [found] = recurring_expenses(entries, NOW, [])

    assert found.account_id == new


def test_the_day_is_the_median_of_the_first_charge_of_each_of_the_last_three_months() -> None:
    entries = [
        seen("CONDOMINIO", NOW, "-300.00", HOME, day=26),
        seen("CONDOMINIO", NOW, "-20.00", HOME, day=12),
        seen("CONDOMINIO", NOW.shift(-1), "-20.00", HOME, day=8),
        seen("CONDOMINIO", NOW.shift(-1), "-300.00", HOME, day=25),
        seen("CONDOMINIO", NOW.shift(-2), "-320.00", HOME, day=10),
        seen("CONDOMINIO", NOW.shift(-3), "-320.00", HOME, day=29),  # fora da janela
    ]

    [found] = recurring_expenses(entries, NOW, [])

    # Primeiros lançamentos dos três últimos meses: 12, 8 e 10 (a mediana é 10). Com todos os
    # lançamentos desses meses a mediana seria 12, e com o mês de fora, 12 ou 25.
    assert found.day == 10
    assert found.amount == Decimal("320.00")  # a soma do mês mais recente


def test_a_due_date_that_moved_recently_follows_the_recent_months() -> None:
    days = (5, 5, 5, 20, 20, 20)  # do mais antigo ao mais novo
    entries = [
        seen("CONDOMINIO", NOW.shift(i - 5), "-300.00", HOME, day=day) for i, day in enumerate(days)
    ]

    [found] = recurring_expenses(entries, NOW, [])

    assert found.day == 20


def test_a_yearly_expense_with_two_occurrences_uses_the_lower_day() -> None:
    entries = [
        seen("IPVA SP", NOW.shift(-1), "-1500.00", day=12),
        seen("IPVA SP", NOW.shift(-13), "-1500.00", day=10),
    ]

    [found] = recurring_expenses(entries, NOW.shift(-1), [])

    assert found.day == 10


def fixed(
    pattern: str,
    category: uuid.UUID | None,
    amount: str = "55.90",
    every: int = 1,
    end: YearMonth | None = None,
) -> Fixed:
    return Fixed(pattern, category, Decimal(amount), every, end)


def test_a_recurring_with_the_same_name_hides_the_suggestion_whatever_its_category() -> None:
    entries = monthly("NETFLIX.COM", "-55.90", 4, FUN)

    assert recurring_expenses(entries, NOW, [], [fixed("NETFLIX.COM", None, "10.00", 12)]) == []
    assert recurring_expenses(entries, NOW, [], [fixed("NETFLIX.COM", HOME)]) == []


def test_a_recurring_with_the_same_category_interval_and_a_close_amount_hides_it() -> None:
    entries = monthly("NETFLIX.COM", "-55.90", 4, FUN)

    assert recurring_expenses(entries, NOW, [], [fixed("ASSINATURA DE VIDEO", FUN, "60.00")]) == []


def test_a_recurring_that_does_not_match_leaves_the_suggestion_alone() -> None:
    entries = monthly("NETFLIX.COM", "-55.90", 4, FUN)
    others = [
        fixed("OUTRA COISA", HOME),  # outra categoria
        fixed("OUTRA COISA", FUN, every=2),  # outro intervalo
        fixed("OUTRA COISA", FUN, amount="100.00"),  # valor mais de 30% diferente
        fixed("OUTRA COISA", None),  # sem categoria só cobre pelo nome
    ]

    assert len(recurring_expenses(entries, NOW, [], others)) == 1


def test_a_recurring_without_category_never_hides_a_suggestion_without_category() -> None:
    entries = monthly("NETFLIX.COM", "-55.90", 4)  # sem categoria

    assert len(recurring_expenses(entries, NOW, [], [fixed("OUTRA COISA", None)])) == 1
    assert recurring_expenses(entries, NOW, [], [fixed("NETFLIX.COM", None)]) == []


def test_a_recurring_that_ends_before_the_next_expected_month_does_not_cover_it() -> None:
    entries = monthly("NETFLIX.COM", "-55.90", 4, FUN)  # o próximo mês esperado é NOW + 1

    assert len(recurring_expenses(entries, NOW, [], [fixed("NETFLIX.COM", FUN, end=NOW)])) == 1
    ends_next = [fixed("NETFLIX.COM", FUN, end=NOW.shift(1))]
    assert recurring_expenses(entries, NOW, [], ends_next) == []


def test_many_found_expenses_against_many_recurrings_stay_fast() -> None:
    def name(i: int) -> str:
        return "SERVICO " + "".join(chr(65 + (i // 26**k) % 26) for k in range(3))

    entries = [seen(name(i), NOW.shift(-m), "-100.00", FUN) for i in range(3_000) for m in range(3)]
    # Mesma categoria e intervalo, valor longe: nenhum cobre, então cada gasto olha os 200.
    others = [fixed(f"OUTRO {name(i)}", FUN, amount="900.00") for i in range(200)]

    started = time.perf_counter()
    found = recurring_expenses(entries, NOW, [], others)

    assert len(found) == 20  # o teto de sugestões
    assert time.perf_counter() - started < 2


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
