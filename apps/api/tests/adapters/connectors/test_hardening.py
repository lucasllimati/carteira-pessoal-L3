"""Arquivos hostis: devem virar erro de arquivo/linha, nunca exceção (500) nem estouro."""

import io
import zipfile

import openpyxl.xml
import pytest
from openpyxl import Workbook

from carteira.adapters.connectors import b3_negociacao
from carteira.adapters.connectors.b3_negociacao.parser import parse_b3_negociacao
from carteira.adapters.connectors.base import RowError, parse_decimal, parse_ticker
from carteira.adapters.connectors.template_csv.parser import parse_template_csv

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
ROW = ["10/01/2026", "Compra", "Mercado à Vista", "-", "X", "ITSA4", 1, 10.0, 10.0]


def workbook_bytes(rows: int = 1) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(HEADER)
    for _ in range(rows):
        sheet.append(ROW)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def replace_member(content: bytes, name: str, data: bytes) -> bytes:
    source = zipfile.ZipFile(io.BytesIO(content))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            target.writestr(item.filename, data if item.filename == name else source.read(item))
        if name not in source.namelist():
            target.writestr(name, data)
    return out.getvalue()


def test_openpyxl_uses_defusedxml() -> None:
    assert openpyxl.xml.DEFUSEDXML is True


def test_zip_bomb_is_rejected_before_parsing() -> None:
    bomb = replace_member(workbook_bytes(), "xl/sharedStrings.xml", b" " * 30_000_000)

    result = parse_b3_negociacao(bomb)

    assert result.trades == []
    assert result.errors[0].line == 0


def test_malformed_sheet_xml_is_a_file_error() -> None:
    broken = replace_member(workbook_bytes(), "xl/worksheets/sheet1.xml", b"<worksheet><broken")

    result = parse_b3_negociacao(broken)

    assert result.trades == []
    assert result.errors[0].line == 0


def test_dtd_in_sheet_is_a_file_error() -> None:
    evil = (
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>'
        b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        b"<sheetData><row><c><v>&a;</v></c></row></sheetData></worksheet>"
    )

    result = parse_b3_negociacao(replace_member(workbook_bytes(), "xl/worksheets/sheet1.xml", evil))

    assert result.trades == []
    assert result.errors[0].line == 0


def test_row_limit_stops_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(b3_negociacao.parser, "MAX_ROWS", 3)

    result = parse_b3_negociacao(workbook_bytes(rows=5))

    assert len(result.trades) == 3
    assert result.errors[-1].line == 0
    # Reenviar o mesmo arquivo não traz o resto: a mensagem diz o que fazer (DE-14).
    assert "períodos menores" in result.errors[-1].message


@pytest.mark.parametrize("raw", ["1E+40", "9E+999999", "123456789012345678901234"])
def test_absurd_numbers_are_rejected(raw: str) -> None:
    with pytest.raises(RowError):
        parse_decimal(raw, decimal_comma=False)


def test_absurd_price_in_csv_is_a_line_error() -> None:
    result = parse_template_csv(
        b"data,ticker,operacao,quantidade,preco\n2026-01-10,ITSA4,C,1,1E+40\n"
    )

    assert result.trades == []
    assert result.errors[0].line == 2


def test_oversized_csv_field_is_a_file_error() -> None:
    content = b"data;ticker;operacao;quantidade;preco\n10/01/2026;" + b"A" * 200_000 + b";C;1;1\n"

    result = parse_template_csv(content)

    assert result.trades == []
    assert result.errors[0].line == 0


@pytest.mark.parametrize("raw", ["ITSA4\u202e", "A" * 13, "PETR 4", "<b>", ""])
def test_ticker_must_look_like_a_ticker(raw: str) -> None:
    with pytest.raises(RowError):
        parse_ticker(raw)


@pytest.mark.parametrize(
    ("raw", "expected"), [(" itsa4 ", "ITSA4"), ("BRK.B", "BRK.B"), ("VOO", "VOO")]
)
def test_valid_tickers_are_normalized(raw: str, expected: str) -> None:
    assert parse_ticker(raw) == expected
