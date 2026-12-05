"""Nota de empréstimo (aluguel): contratos liquidados lidos do texto da nota."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from carteira.adapters.connectors.sinacor.lending import parse_lending

NOTE = (Path(__file__).parents[2] / "fixtures" / "sinacor" / "nota-emprestimo.txt").read_text(
    encoding="utf-8"
)


def test_each_contract_of_the_note_is_read() -> None:
    result = parse_lending(NOTE)

    assert not result.errors
    assert not result.warnings
    first, second = result.settlements
    assert (first.note_number, first.ticker, first.lender) == ("55001", "WXYZ3", True)
    assert (first.opened_on, first.due_on, first.settled_on) == (
        date(2026, 3, 2),
        date(2026, 4, 2),
        date(2026, 3, 20),
    )
    assert (first.rate, first.original, first.settled, first.open) == (Decimal("5.20"), 100, 100, 0)
    assert (first.gross, first.withheld, first.net) == (
        Decimal("12.00"),
        Decimal("-2.70"),
        Decimal("9.30"),
    )
    assert (second.ticker, second.original, second.settled, second.open) == (
        "ABCD11",
        2000,
        500,
        1500,
    )
    assert (second.contract_value, second.emoluments) == (Decimal("10000.00"), Decimal("-0.40"))


def test_totals_that_do_not_add_up_are_warned_not_refused() -> None:
    result = parse_lending(NOTE.replace("15,19", "99,99"))

    assert len(result.settlements) == 2
    assert [w.line for w in result.warnings] == [1]


def test_a_contract_with_a_missing_field_refuses_the_whole_sheet() -> None:
    result = parse_lending(NOTE.replace("Remuneração: 8,00", ""))

    assert result.settlements == []
    assert [e.line for e in result.errors] == [1]
    assert "8,00" not in result.errors[0].message


def test_a_sheet_that_is_not_a_lending_note_is_refused() -> None:
    result = parse_lending("NOTA DE NEGOCIAÇÃO\nqualquer coisa")

    assert result.settlements == []
    assert "empréstimo" in result.errors[0].message


def test_blank_pages_are_ignored() -> None:
    result = parse_lending(NOTE + "\n\f\n   \n")

    assert len(result.settlements) == 2
    assert not result.errors


def test_a_borrower_note_is_marked_as_such() -> None:
    result = parse_lending(NOTE.replace("Doador ", "Tomador"))

    assert [s.lender for s in result.settlements] == [False, False]
