"""Somas sugeridas, tabela colada e a categoria de sempre."""

import uuid
from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.finance.guess import History
from carteira.domain.finance.matching import Side, suggest_sums
from carteira.domain.finance.rule_table import parse_table

D = Decimal


def side(left: str, on: str = "2026-11-10", missing: str = "0") -> Side:
    return Side(uuid.uuid4(), "X", date.fromisoformat(on), D(left), D(missing))


def test_payments_that_close_the_bill_to_the_cent() -> None:
    bill = side("100.00")
    a, b, c = side("37.00"), side("63.00"), side("12.00")
    [found] = suggest_sums([a, b, c], [bill])
    assert (found.expense_id, found.income_ids) == (bill.id, (a.id, b.id))
    assert suggest_sums([a, side("62.99")], [bill]) == []


def test_three_payments_and_what_is_missing_of_a_split() -> None:
    split = side("300.00", missing="60.00")
    parts = [side("10.00"), side("20.00"), side("30.00")]
    [found] = suggest_sums(parts, [split])
    assert found.income_ids == tuple(p.id for p in parts)


@pytest.mark.parametrize(
    "incomes",
    [
        [side("40.00"), side("60.00"), side("30.00"), side("70.00")],  # dois jeitos
        [side("40.00", "2026-12-20"), side("60.00")],  # longe demais
        [side("100.00"), side("5.00")],  # uma só já fecha: não é soma
    ],
)
def test_no_guess_when_it_is_not_clear(incomes: list[Side]) -> None:
    assert suggest_sums(incomes, [side("100.00")]) == []


def test_each_payment_goes_to_one_sum_only() -> None:
    incomes = [side("40.00"), side("60.00")]
    assert len(suggest_sums(incomes, [side("100.00"), side("100.00", "2026-11-09")])) == 1


def test_the_table_with_and_without_a_header() -> None:
    [line] = parse_table("Loja;Subcategoria;Categoria;Palavra chave\nPosto Z;Gasolina;Carro;POSTO")
    assert (line.pattern, line.category) == ("POSTO", "Carro")
    assert (line.subcategory, line.title, line.number) == ("Gasolina", "Posto Z", 2)
    [plain] = parse_table('\n"uber"\tTransporte\n')
    assert (plain.pattern, plain.category, plain.title) == ("uber", "Transporte", "")
    assert parse_table(" \n") == []


def test_always_needs_two_equal_choices_and_a_text_that_says_who() -> None:
    out, back = D(-1), D(1)
    seen = [("LOJA", out, "a"), ("LOJA", out, "a"), ("BAR", out, "a"), ("PIX ENVIADO", out, "a")]
    history = History([*seen, ("PIX ENVIADO", out, "a"), ("LOJA", back, "b")])
    assert history.always("LOJA", out) == "a"
    assert history.always("LOJA", back) is None
    assert history.always("BAR", out) is None
    assert history.always("PIX ENVIADO", out) is None
    assert History([*seen, ("LOJA", out, "b")]).always("LOJA", out) is None
