"""Leitor do Excel "Negociação" da Área do Investidor B3, com planilhas sintéticas."""

import io
from datetime import date
from decimal import Decimal

from openpyxl import Workbook

from carteira.adapters.connectors.b3_negociacao.parser import parse_b3_negociacao
from carteira.domain.ledger import TradeSide

HEADER = [
    "Data do Negócio",
    "Tipo de Movimentação",
    "Mercado",
    "Prazo/Vencimento",
    "Instituição",
    "Código de Negociação",
    "Quantidade",
    "Preço",
    "Valor",
]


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


def test_parses_buy_and_sell_rows() -> None:
    result = parse_b3_negociacao(
        xlsx(
            [
                "10/01/2026",
                "Compra",
                "Mercado à Vista",
                "-",
                "CORRETORA X",
                "ITSA4",
                100,
                10.53,
                1053.0,
            ],
            [
                "15/01/2026",
                "Venda",
                "Mercado à Vista",
                "-",
                "CORRETORA X",
                "ITSA4",
                40,
                11.2,
                448.0,
            ],
        )
    )

    assert result.errors == []
    buy, sell = result.trades
    assert buy.trade_date == date(2026, 1, 10)
    assert buy.side is TradeSide.BUY
    assert buy.quantity == Decimal("100")
    assert buy.unit_price.amount == Decimal("10.53")
    assert buy.institution == "CORRETORA X"
    assert buy.fees.amount == Decimal(0)
    assert sell.side is TradeSide.SELL
    assert sell.unit_price.amount == Decimal("11.2")


def test_fractional_market_ticker_drops_the_f_suffix() -> None:
    result = parse_b3_negociacao(
        xlsx(["10/01/2026", "Compra", "Mercado Fracionário", "-", "X", "ITSA4F", 7, 10.0, 70.0])
    )

    assert result.trades[0].ticker == "ITSA4"


def test_accepts_real_dates_and_text_numbers() -> None:
    from datetime import datetime  # noqa: PLC0415

    result = parse_b3_negociacao(
        xlsx(
            [
                datetime(2026, 1, 10),  # noqa: DTZ001 - Excel devolve datas sem fuso
                "Compra",
                "Mercado à Vista",
                "-",
                "X",
                "PETR4",
                "10",
                "R$ 30,50",
                "305",
            ]
        )
    )

    trade = result.trades[0]
    assert trade.trade_date == date(2026, 1, 10)
    assert trade.unit_price.amount == Decimal("30.50")


def test_invalid_row_is_reported_with_its_line() -> None:
    result = parse_b3_negociacao(
        xlsx(
            ["10/01/2026", "Compra", "Mercado à Vista", "-", "X", "ITSA4", 100, 10.0, 1000.0],
            ["10/01/2026", "Bonificação", "Mercado à Vista", "-", "X", "ITSA4", 10, 0, 0],
        )
    )

    assert len(result.trades) == 1
    assert result.errors[0].line == 3


def test_missing_columns_is_a_file_error() -> None:
    result = parse_b3_negociacao(
        xlsx(["10/01/2026", "ITSA4"], header=["Data do Negócio", "Ticker"])
    )

    assert result.trades == []
    assert result.errors[0].line == 1
    assert "Tipo de Movimentação" in result.errors[0].message


def test_corrupt_file_is_a_file_error() -> None:
    result = parse_b3_negociacao(b"PK\x03\x04not really a workbook")

    assert result.trades == []
    assert result.errors[0].line == 0


def test_blank_rows_are_skipped() -> None:
    result = parse_b3_negociacao(
        xlsx(
            [None, None, None, None, None, None, None, None, None],
            ["10/01/2026", "Compra", "Mercado à Vista", "-", "X", "ITSA4", 1, 10.0, 10.0],
        )
    )

    assert len(result.trades) == 1
    assert result.errors == []


def test_the_broker_is_optional_and_never_an_account_number() -> None:
    def broker(raw: object) -> str | None:
        row = ["10/01/2026", "Compra", "Mercado à Vista", "-", raw, "ITSA4", 100, 10.53, 1053.0]
        [trade] = parse_b3_negociacao(xlsx(row)).trades
        return trade.institution

    assert broker("XP INVESTIMENTOS CCTVM S/A") == "XP"
    assert broker("  Corretora\u200b   Nova ") == "Corretora Nova"
    assert broker(None) is None
    assert broker("Corretora X conta 12345-6") is None
    assert broker("A" * 200) == "A" * 80

    header = [label for label in HEADER if label != "Instituição"]
    row = ["10/01/2026", "Compra", "Mercado à Vista", "-", "ITSA4", 100, 10.53, 1053.0]
    [trade] = parse_b3_negociacao(xlsx(row, header=header)).trades
    assert trade.institution is None
