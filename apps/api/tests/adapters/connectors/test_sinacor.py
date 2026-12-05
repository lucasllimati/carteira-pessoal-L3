"""Leitor do texto de nota de corretagem (SINACOR) com notas inventadas."""

import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from carteira.adapters.connectors.sinacor.parser import parse_notes
from carteira.domain.ledger import TradeSide

FIXTURES = Path(__file__).parents[2] / "fixtures" / "sinacor"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


BUY, SELL = fixture("nota-compra.txt"), fixture("nota-venda.txt")
# Uma folha por nota, separadas como o extrator de PDF separa.
TEXT = BUY + "\f\n" + SELL


def test_reads_each_page_with_its_own_totals_as_a_note() -> None:
    result = parse_notes(TEXT)

    assert result.errors == []
    assert [(n.number, n.trade_date, n.settlement_date) for n in result.notes] == [
        ("1001", date(2026, 3, 10), date(2026, 3, 12)),
        ("1002", date(2026, 3, 10), date(2026, 3, 12)),
    ]


def test_reads_the_trades_with_the_ticker_only_when_the_note_has_it() -> None:
    first = parse_notes(TEXT).notes[0]

    assert [(t.side, t.ticker, t.title, t.quantity, t.price, t.value) for t in first.trades] == [
        (
            TradeSide.BUY,
            "ABCD11",
            "FII INVENTADO LOG ABCD11 CI",
            Decimal(10),
            Decimal("100.00"),
            Decimal("1000.00"),
        ),
        (
            TradeSide.BUY,
            None,
            "EMPRESA INVENTADA ON NM",
            Decimal(5),
            Decimal("10.00"),
            Decimal("50.00"),
        ),
    ]


@pytest.mark.fiscal
def test_costs_leave_the_withheld_tax_out() -> None:
    """Perguntão IRPF 2026, pergunta 708 (caso custos-001): o IRRF não é custo."""
    buy, sell = parse_notes(TEXT).notes

    assert (buy.costs, buy.withheld) == (Decimal("5.24"), Decimal("0.00"))
    assert (sell.costs, sell.withheld) == (Decimal("0.18"), Decimal("0.02"))


@pytest.mark.fiscal
@pytest.mark.parametrize(
    ("net", "line", "retained"),
    [
        ("549,80 C", "base R$550,00 0,02", True),  # saiu do líquido: foi retido
        ("549,82 C", "base R$550,00 0,02", False),  # impresso, mas não descontado
        ("549,82 C", "base R$550,00 0,00", True),  # a nota diz que nada foi retido
    ],
)
def test_the_withheld_tax_counts_only_when_the_net_amount_shows_it(
    net: str, line: str, retained: bool
) -> None:
    """irrf-007. Só se compensa o que foi retido (Lei 11.033/2004, art. 2º, § 1º): o "Líquido
    para" mostra se o valor impresso saiu do dinheiro."""
    changed = SELL.replace("549,80 C", net).replace("base R$550,00 0,02", line)

    [note] = parse_notes(changed).notes

    assert note.withheld_retained is retained


@pytest.mark.fiscal
@pytest.mark.parametrize(
    ("net", "printed", "retained"),
    [("549,78 C", "0,04", True), ("549,77 C", "0,05", False), ("544,82 C", "5,00", False)],
)
def test_a_withholding_bigger_than_the_law_takes_is_not_trusted(
    net: str, printed: str, retained: bool
) -> None:
    """irrf-007. Lei 11.033/2004, art. 2º, § 1º: 0,005% das vendas. Muito acima disso é
    leitura errada ou arquivo adulterado, mesmo que o líquido feche."""
    changed = SELL.replace("549,80 C", net).replace(
        "base R$550,00 0,02", f"base R$550,00 {printed}"
    )

    [note] = parse_notes(changed).notes

    assert note.withheld_retained is retained


def test_a_note_without_the_withholding_line_says_nothing_about_it() -> None:
    silent = SELL.replace("I.R.R.F. s/ operações, base R$550,00 0,02", "").replace(
        "549,80 C", "549,82 C"
    )

    [note] = parse_notes(silent).notes

    assert (note.withheld, note.withheld_retained) == (Decimal("0.00"), False)


@pytest.mark.fiscal
def test_every_fee_listed_in_the_note_is_a_cost_and_a_credit_reduces_it() -> None:
    """Perguntão IRPF 2026, pergunta 708 (caso custos-001): "corretagens, emolumentos etc."."""
    changed = BUY.replace(
        "Taxa de Custódia                0,00", "Taxa de Custódia                2,00 D"
    ).replace("Outros                          0,00", "Outros                          0,50 C")
    changed = changed.replace("1.055,24 D", "1.056,74 D")

    [note] = parse_notes(changed).notes

    assert note.costs == Decimal("6.74")


def test_a_note_continued_on_a_second_page_is_one_note() -> None:
    head = BUY.split(" 1-BOVESPA")[0]
    lines = [line for line in BUY.splitlines() if "-BOVESPA " in line]
    first = head + lines[0] + "\n"
    second = BUY.replace(lines[0] + "\n", "")

    result = parse_notes(first + "\f\n" + second)

    [note] = result.notes
    assert (result.errors, len(note.trades)) == ([], 2)


def test_a_continuation_with_another_number_is_refused() -> None:
    first = BUY.split("     Resumo dos")[0]

    result = parse_notes(first + "\f\n" + SELL)

    assert result.notes == []
    assert "sem o resumo" in result.errors[0].message


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("1.055,24 D", "1.099,00 D", "não fecham"),
        ("1.050,00 D", "999,00 D", "não fecham"),
        ("10     100,00     1.000,00 D", "10     100,00     900,00 D", "quantidade vezes preço"),
        ("C VISTA      FII", "C OPCAO DE COMPRA FII", "mercado"),
        ("Líquido para 12/03/2026", "Total para 12/03/2026", "incompleta"),
        ("Nr. nota Folha Data pregão", "Cabeçalho diferente", "reconhecida"),
    ],
)
def test_what_does_not_add_up_is_refused_with_the_reason(old: str, new: str, message: str) -> None:
    result = parse_notes(BUY.replace(old, new, 1))

    assert result.notes == []
    assert message in result.errors[0].message


def test_dates_at_the_end_of_the_calendar_do_not_break_the_reading() -> None:
    last = BUY.replace("10/03/2026", "31/12/9999").replace("12/03/2026", "31/12/9999")

    result = parse_notes(last)

    assert len(result.notes) + len(result.errors) >= 1


@pytest.mark.parametrize("settles", ["09/03/2026", "12/04/2026"])
def test_a_settlement_before_or_long_after_the_trade_date_is_refused(settles: str) -> None:
    result = parse_notes(BUY.replace("Líquido para 12/03/2026", f"Líquido para {settles}"))

    assert result.notes == []
    assert "datas" in result.errors[0].message


def test_a_long_run_of_spaces_does_not_stall_the_reader() -> None:
    """Texto posto na folha para a expressão regular retroceder (auditoria, ADR 0017)."""
    bait = " 1-BOVESPA C VISTA X" * 6 + " " * 300_000 + "!"
    started = time.monotonic()

    result = parse_notes(BUY.replace(" 1-BOVESPA C VISTA", f"{bait}\n 1-BOVESPA C VISTA", 1))

    assert time.monotonic() - started < 3
    assert result.errors


def test_a_text_that_is_not_a_note_is_refused() -> None:
    result = parse_notes("extrato qualquer\nsem nada")

    assert result.notes == []
    assert result.errors
