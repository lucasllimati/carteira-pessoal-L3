"""Notas que a importação mostra: o texto concorda com o número (1 negócio, 2 negócios)."""

from carteira.application.imports import _source_notes
from carteira.application.reconcile import SourceMatch


def test_one_twin_trade_is_written_in_the_singular() -> None:
    [note] = _source_notes(SourceMatch(duplicates={0: 0}), statement_first=True)

    assert note.startswith("1 negócio já veio pelo extrato de Movimentação: ")
    assert "não foi duplicado e passou a usar a data do pregão." in note


def test_several_twin_trades_are_written_in_the_plural() -> None:
    [note] = _source_notes(SourceMatch(duplicates={0: 0, 1: 1}), statement_first=True)

    assert note.startswith("2 negócios já vieram pelo extrato de Movimentação: ")
    assert "não foram duplicados e passaram a usar a data do pregão." in note


def test_settled_twins_agree_with_the_number() -> None:
    [one] = _source_notes(SourceMatch(duplicates={0: 0}), statement_first=False)
    [many] = _source_notes(SourceMatch(duplicates={0: 0, 1: 1}), statement_first=False)

    assert one == "1 liquidação já estava lançada por outra fonte e não foi duplicada."
    assert many == "2 liquidações já estavam lançadas por outra fonte e não foram duplicadas."


def test_near_misses_agree_with_the_number() -> None:
    [one] = _source_notes(SourceMatch(near_misses=1), statement_first=True)
    [many] = _source_notes(SourceMatch(near_misses=3), statement_first=True)

    assert one.startswith("1 lançamento parece já existir por outra fonte")
    assert many.startswith("3 lançamentos parecem já existir por outra fonte")


def test_no_note_without_twins_or_near_misses() -> None:
    assert _source_notes(SourceMatch(), statement_first=True) == ()


def test_notes_never_use_the_optional_plural_in_parentheses() -> None:
    notes = _source_notes(SourceMatch(duplicates={0: 0}, near_misses=2), statement_first=True)

    assert not any("(s)" in note or "(ões)" in note for note in notes)
