"""Leitor do Excel "Movimentação" da Área do Investidor B3 (planilhas sintéticas)."""

import io
from datetime import date
from decimal import Decimal

from openpyxl import Workbook

from carteira.adapters.connectors.b3_movimentacao.parser import parse_b3_movimentacao
from carteira.adapters.connectors.xlsx import first_row_labels
from carteira.domain.income import IncomeKind
from carteira.domain.money import Currency, Money

HEADER = [
    "Entrada/Saída",
    "Data",
    "Movimentação",
    "Produto",
    "Instituição",
    "Quantidade",
    "Preço unitário",
    "Valor da Operação",
]
BROKER = "CORRETORA EXEMPLO S.A."


def xlsx(*rows: list[object], header: list[str] | None = None) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(header if header is not None else HEADER)
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_reads_the_three_kinds_of_income() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "15/01/2026", "Dividendo", "ITSA4 - ITAUSA S.A.", BROKER, 100, 0.25, 25.0],
            [
                "Credito",
                "20/01/2026",
                "Juros Sobre Capital Próprio",
                "BBAS3 - BANCO DO BRASIL S.A.",
                BROKER,
                10,
                "0,85",
                "R$ 7,23",
            ],
            ["Credito", "14/02/2026", "Rendimento", "MXRF11 - MAXI RENDA FII", BROKER, 50, 0.1, 5],
        )
    )

    assert result.errors == []
    assert result.trades == []
    assert [(e.pay_date, e.ticker, e.kind, e.amount, e.quantity) for e in result.income] == [
        (
            date(2026, 1, 15),
            "ITSA4",
            IncomeKind.DIVIDEND,
            Money(Decimal("25.0"), Currency.BRL),
            Decimal(100),
        ),
        (
            date(2026, 1, 20),
            "BBAS3",
            IncomeKind.JCP,
            Money(Decimal("7.23"), Currency.BRL),
            Decimal(10),
        ),
        (
            date(2026, 2, 14),
            "MXRF11",
            IncomeKind.FII_INCOME,
            Money(Decimal(5), Currency.BRL),
            Decimal(50),
        ),
    ]


def test_ignores_debits_and_movements_that_are_not_income() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            [
                "Credito",
                "12/01/2026",
                "Transferência - Liquidação",
                "ITSA4 - ITAUSA",
                BROKER,
                100,
                10,
                1000,
            ],
            ["Debito", "13/01/2026", "Dividendo", "ITSA4 - ITAUSA", BROKER, 100, 0.25, 25],
            ["Credito", "14/01/2026", "Desdobro", "ITSA4 - ITAUSA", BROKER, 10, "-", "-"],
            [
                "Credito",
                "15/01/2026",
                "Dividendo - Transferido",
                "ITSA4 - ITAUSA",
                BROKER,
                100,
                0.1,
                10,
            ],
        )
    )

    assert result.errors == []
    assert [(e.kind, e.amount.amount) for e in result.income] == [
        (IncomeKind.DIVIDEND, Decimal(10))
    ]


def test_fixed_income_without_ticker_and_missing_value_are_line_errors() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            [
                "Credito",
                "15/01/2026",
                "Rendimento",
                "CDB - BANCO EXEMPLO S/A",
                BROKER,
                1,
                "-",
                12.5,
            ],
            ["Credito", "16/01/2026", "Dividendo", "ITSA4 - ITAUSA", BROKER, 100, "-", "-"],
            ["Credito", "17/01/2026", "Dividendo", "ITSA4 - ITAUSA", BROKER, 100, 0.2, 20],
        )
    )

    assert [e.line for e in result.errors] == [2, 3]
    assert len(result.income) == 1


def test_missing_columns_is_a_file_error() -> None:
    result = parse_b3_movimentacao(xlsx(header=["Data", "Produto"]))

    assert result.income == []
    assert result.errors[0].line == 1


def test_hostile_file_is_rejected_without_details() -> None:
    result = parse_b3_movimentacao(b"PK\x03\x04 isto nao e um zip")

    assert result.income == []
    assert result.errors[0].line == 0


def test_header_sniffing_tells_the_two_b3_reports_apart() -> None:
    labels = first_row_labels(xlsx())

    assert labels is not None
    assert "entrada/saida" in labels
    assert first_row_labels(b"nao e excel") is None


def test_value_with_more_than_two_decimals_is_a_line_error() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "15/01/2026", "Dividendo", "ITSA4 - ITAUSA", BROKER, 100, 0.2, 20.005],
            ["Credito", "16/01/2026", "Dividendo", "BBAS3 - BB", BROKER, 10, 0.5, 5],
        )
    )

    assert [error.line for error in result.errors] == [2]
    assert [event.ticker for event in result.income] == ["BBAS3"]
