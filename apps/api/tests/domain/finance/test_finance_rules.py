"""Finanças: texto comparável, regras de categoria e transferências sugeridas."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.finance.categories import DEFAULT_CATEGORIES, CategoryKind, fallback_name
from carteira.domain.finance.rules import Rule, pick, suggest_pattern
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
