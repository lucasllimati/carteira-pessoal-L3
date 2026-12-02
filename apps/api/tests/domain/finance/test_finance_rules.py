"""Finanças: texto comparável, regras de categoria e transferências sugeridas."""

import time
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.finance.categories import DEFAULT_CATEGORIES, CategoryKind, fallback_name
from carteira.domain.finance.rules import Entry, Rule, pick, rule_effect, suggest_pattern
from carteira.domain.finance.text import normalize
from carteira.domain.finance.transfers import Movement, suggest_transfers

ACCOUNT_A = uuid.UUID(int=1)
ACCOUNT_B = uuid.UUID(int=2)
GROCERIES = uuid.UUID(int=10)
TRANSPORT = uuid.UUID(int=11)
FUEL = uuid.UUID(int=12)


def rule(
    pattern: str,
    category: uuid.UUID,
    *,
    account: uuid.UUID | None = None,
    low: str | None = None,
    high: str | None = None,
    second: int = 0,
) -> Rule:
    return Rule(
        id=uuid.uuid4(),
        pattern=normalize(pattern),
        category_id=category,
        account_id=account,
        min_amount=Decimal(low) if low else None,
        max_amount=Decimal(high) if high else None,
        created_at=datetime(2026, 11, 1, 12, 0, second, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Pão de Açúcar  Loja 12 ", "PAO DE ACUCAR LOJA 12"),
        ("UBER *TRIP\tHELP.UBER.COM", "UBER *TRIP HELP.UBER.COM"),
        ("Pix enviado\u200b - Fulano", "PIX ENVIADO - FULANO"),
        ("", ""),
    ],
)
def test_descriptions_are_compared_without_accents_case_or_extra_spaces(
    raw: str, expected: str
) -> None:
    assert normalize(raw) == expected


def test_the_suggested_pattern_drops_numbers_that_change_every_month() -> None:
    assert suggest_pattern("UBER *TRIP 8812 SAO PAULO 03/11") == "UBER *TRIP SAO PAULO"
    assert suggest_pattern("1234 5678") == "1234 5678"  # só números: fica como está


def test_a_rule_matches_when_the_description_contains_its_text() -> None:
    rules = [rule("posto ipiranga", FUEL)]

    assert (
        pick(rules, normalize("COMPRA POSTO IPIRANGA 22"), ACCOUNT_A, Decimal("-150")) == rules[0]
    )
    assert pick(rules, normalize("MERCADO DIA"), ACCOUNT_A, Decimal("-150")) is None


def test_the_most_specific_rule_wins() -> None:
    general = rule("uber", TRANSPORT)
    longer = rule("uber eats", GROCERIES)
    by_account = rule("uber", FUEL, account=ACCOUNT_A)

    assert pick([general, longer], normalize("UBER EATS 1"), ACCOUNT_B, Decimal("-30")) == longer
    assert pick([general, by_account], normalize("UBER 1"), ACCOUNT_A, Decimal("-30")) == by_account
    assert pick([general, by_account], normalize("UBER 1"), ACCOUNT_B, Decimal("-30")) == general


def test_on_a_tie_the_newest_rule_wins() -> None:
    old, new = rule("ifood", GROCERIES, second=1), rule("ifood", TRANSPORT, second=2)

    assert pick([new, old], normalize("IFOOD"), ACCOUNT_A, Decimal("-40")) == new


def test_the_value_range_compares_the_absolute_amount() -> None:
    small = rule("pix", GROCERIES, high="100")
    big = rule("pix", TRANSPORT, low="100.01")

    assert pick([small, big], normalize("PIX"), ACCOUNT_A, Decimal("-80")) == small
    assert pick([small, big], normalize("PIX"), ACCOUNT_A, Decimal("-500")) == big


def test_defaults_have_unique_names_and_a_fallback_per_kind() -> None:
    names = [(c.kind, c.name) for c in DEFAULT_CATEGORIES]

    assert len(names) == len(set(names))
    for kind in CategoryKind:
        assert (kind, fallback_name(kind)) in names


def move(account: uuid.UUID, day: int, amount: str) -> Movement:
    return Movement(uuid.uuid4(), account, date(2026, 11, day), Decimal(amount))


def test_a_transfer_is_the_same_amount_leaving_one_account_and_entering_another() -> None:
    out, inn = move(ACCOUNT_A, 3, "-500.00"), move(ACCOUNT_B, 4, "500.00")
    noise = move(ACCOUNT_B, 4, "499.99")

    assert suggest_transfers([out, noise, inn]) == [(out.id, inn.id)]


def test_no_transfer_inside_one_account_or_far_apart() -> None:
    out = move(ACCOUNT_A, 1, "-500.00")

    assert suggest_transfers([out, move(ACCOUNT_A, 1, "500.00")]) == []
    assert suggest_transfers([out, move(ACCOUNT_B, 5, "500.00")]) == []


def test_each_movement_pairs_once_with_the_closest_date() -> None:
    out = move(ACCOUNT_A, 10, "-200.00")
    far, near = move(ACCOUNT_B, 12, "200.00"), move(ACCOUNT_B, 10, "200.00")

    assert suggest_transfers([out, far, near]) == [(out.id, near.id)]


@given(st.lists(st.tuples(st.booleans(), st.integers(1, 28), st.integers(-3, 3)), max_size=12))
def test_suggestions_never_reuse_a_movement(items: list[tuple[bool, int, int]]) -> None:
    movements = [
        move(ACCOUNT_A if first else ACCOUNT_B, day, str(amount * 100))
        for first, day, amount in items
        if amount
    ]

    pairs = suggest_transfers(movements)

    used = [movement_id for pair in pairs for movement_id in pair]
    assert len(used) == len(set(used))


def _naive(movements: list[Movement]) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """A regra escrita do jeito mais direto (quadrático), para comparar."""
    used: set[uuid.UUID] = set()
    pairs = []
    for out in sorted((m for m in movements if m.amount < 0), key=lambda m: (m.day, str(m.id))):
        candidates = [
            m
            for m in movements
            if m.amount == -out.amount
            and m.id not in used
            and m.account_id != out.account_id
            and abs((m.day - out.day).days) <= 3
        ]
        if candidates:
            best = min(candidates, key=lambda m: (abs((m.day - out.day).days), m.day, str(m.id)))
            used.add(best.id)
            pairs.append((out.id, best.id))
    return pairs


@given(
    st.lists(
        st.tuples(st.integers(1, 3), st.integers(1, 10), st.sampled_from([-200, -100, 100, 200])),
        max_size=25,
    )
)
def test_the_fast_suggestion_matches_the_plain_rule(items: list[tuple[int, int, int]]) -> None:
    movements = [move(uuid.UUID(int=a), day, str(amount)) for a, day, amount in items]

    assert suggest_transfers(movements) == _naive(movements)


def test_many_equal_movements_are_fast() -> None:
    """Caso hostil: milhares de saídas e entradas iguais no mesmo dia (antes, quadrático)."""
    movements = [move(ACCOUNT_A, 5, "-1.00") for _ in range(20_000)]
    movements += [move(ACCOUNT_A, 5, "1.00") for _ in range(20_000)]  # mesma conta: não pareia
    movements += [move(ACCOUNT_B, 6, "1.00") for _ in range(20_000)]
    started = time.perf_counter()

    pairs = suggest_transfers(movements)

    assert len(pairs) == 20_000
    assert time.perf_counter() - started < 3


def test_a_rule_made_from_a_description_with_numbers_matches_it() -> None:
    """O texto sugerido tira os números; a regra casa com a descrição que os tem."""
    description = "UBER *TRIP 8812 SAO PAULO 03/11"
    made = rule(suggest_pattern(description), TRANSPORT)

    assert pick([made], normalize(description), ACCOUNT_A, Decimal("-30")) == made
    assert (
        pick([made], normalize("UBER *TRIP 9001 SAO PAULO 04/11"), ACCOUNT_A, Decimal("-9")) == made
    )


@given(st.text(alphabet="ABCXYZ 0123456789/*-.", min_size=1, max_size=40))
def test_the_suggested_rule_always_matches_its_own_description(description: str) -> None:
    pattern = suggest_pattern(description)
    if len(pattern) < 3:  # a aplicação recusa texto curto
        return
    made = rule(pattern, GROCERIES)

    assert pick([made], normalize(description), ACCOUNT_A, Decimal("-1")) == made


def test_a_rule_only_takes_entries_of_its_direction() -> None:
    """Regra de categoria de gasto pega saídas; de receita, entradas."""
    spending = Rule(
        id=uuid.uuid4(),
        pattern="PIX",
        category_id=GROCERIES,
        account_id=None,
        min_amount=None,
        max_amount=None,
        created_at=datetime(2026, 11, 1, tzinfo=UTC),
        direction="out",
    )

    assert pick([spending], "PIX", ACCOUNT_A, Decimal("-10")) == spending
    assert pick([spending], "PIX", ACCOUNT_A, Decimal("10")) is None


def test_transfers_pair_only_in_the_same_currency() -> None:
    out = Movement(uuid.uuid4(), ACCOUNT_A, date(2026, 11, 3), Decimal("-100"), "BRL")
    dollars = Movement(uuid.uuid4(), ACCOUNT_B, date(2026, 11, 3), Decimal("100"), "USD")
    reais = Movement(uuid.uuid4(), ACCOUNT_B, date(2026, 11, 5), Decimal("100"), "BRL")

    assert suggest_transfers([out, dollars, reais]) == [(out.id, reais.id)]


def entry(
    text: str, amount: str, category: uuid.UUID | None = None, *, manual: bool = False
) -> Entry:
    return Entry(normalize(text), ACCOUNT_A, Decimal(amount), category, manual)


def test_the_effect_counts_matches_changes_and_manual_choices_kept() -> None:
    candidate = rule("posto shell", FUEL, second=9)
    entries = [
        entry("POSTO SHELL 123", "-200.00", TRANSPORT),  # muda para combustível
        entry("POSTO SHELL 999", "-150.00", FUEL),  # já está certo
        entry("POSTO SHELL", "-90.00", GROCERIES, manual=True),  # escolha à mão fica
        entry("MERCADO BOM", "-50.00"),  # não casa
    ]

    effect = rule_effect(candidate, [], entries)

    assert (effect.matched, effect.changed, effect.kept_manual) == (3, 1, 1)
    assert effect.examples == [0, 1, 2]


def test_a_more_specific_rule_keeps_winning_in_the_effect() -> None:
    specific = rule("posto shell centro", TRANSPORT, account=ACCOUNT_A)
    candidate = rule("posto", FUEL, second=9)

    effect = rule_effect(candidate, [specific], [entry("POSTO SHELL CENTRO", "-80.00")])

    assert (effect.matched, effect.changed) == (1, 0)


def test_the_effect_shows_at_most_the_limit_of_examples() -> None:
    entries = [entry(f"UBER TRIP {i}", "-10.00") for i in range(9)]

    effect = rule_effect(rule("uber", TRANSPORT), [], entries, limit=5)

    assert (effect.matched, effect.changed, len(effect.examples)) == (9, 9, 5)


def test_defaults_cover_lending_to_others_and_the_common_incomes() -> None:
    names = {(c.kind, c.name) for c in DEFAULT_CATEGORIES}

    assert (CategoryKind.EXPENSE, "Para terceiros (a receber)") in names
    for income in ("Pró-labore", "Lucros e dividendos da empresa", "Dívidas recebidas"):
        assert (CategoryKind.INCOME, income) in names
    assert all(len(c.name) <= 40 for c in DEFAULT_CATEGORIES)
