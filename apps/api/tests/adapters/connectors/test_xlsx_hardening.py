"""Planilhas hostis nos dois leitores da B3: esparsas, células gigantes e strings enormes.

Devem virar erro de arquivo rápido, nunca um laço de horas que prende a API.
"""

import io
import os
import zipfile
from collections.abc import Callable

import pytest
from openpyxl import Workbook

from carteira.adapters.connectors import xlsx
from carteira.adapters.connectors.b3_movimentacao.parser import parse_b3_movimentacao
from carteira.adapters.connectors.b3_negociacao.parser import parse_b3_negociacao
from carteira.adapters.connectors.base import ParseResult, RowError, parse_decimal

NEGOCIACAO = [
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
MOVIMENTACAO = [
    "Entrada/Saída",
    "Data",
    "Movimentação",
    "Produto",
    "Instituição",
    "Quantidade",
    "Preço unitário",
    "Valor da Operação",
]
READERS: list[tuple[str, list[str], Callable[[bytes], ParseResult]]] = [
    ("negociacao", NEGOCIACAO, parse_b3_negociacao),
    ("movimentacao", MOVIMENTACAO, parse_b3_movimentacao),
]
SHEET = "xl/worksheets/sheet1.xml"
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def workbook_bytes(header: list[str], cell: object = "x") -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(header)
    sheet.append([cell] * len(header))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def replace_member(content: bytes, name: str, data: bytes) -> bytes:
    source = zipfile.ZipFile(io.BytesIO(content))
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for item in source.infolist():
            out.writestr(item, data if item.filename == name else source.read(item.filename))
    return target.getvalue()


def sparse_sheet(header: list[str]) -> bytes:
    """Cabeçalho na linha 1 e depois a linha 999.999.999, sem nada entre elas."""
    cells = "".join(
        f'<c r="{chr(65 + i)}1" t="inlineStr"><is><t>{label}</t></is></c>'
        for i, label in enumerate(header)
    )
    return (
        f'<worksheet xmlns="{NS}"><sheetData><row r="1">{cells}</row>'
        f'<row r="999999999"><c r="A999999999" t="inlineStr"><is><t>x</t></is></c></row>'
        "</sheetData></worksheet>"
    ).encode()


@pytest.mark.parametrize(("name", "header", "read"), READERS)
def test_sparse_sheet_stops_at_the_scan_limit(
    name: str,
    header: list[str],
    read: Callable[[bytes], ParseResult],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlsx, "MAX_SCANNED_ROWS", 50)
    content = replace_member(workbook_bytes(header), SHEET, sparse_sheet(header))

    result = read(content)

    assert result.trades == []
    assert result.income == []


@pytest.mark.parametrize(("name", "header", "read"), READERS)
def test_giant_cell_is_a_file_error(
    name: str, header: list[str], read: Callable[[bytes], ParseResult]
) -> None:
    result = read(workbook_bytes(header, cell="a" * (xlsx.MAX_CELL_CHARS + 1)))

    assert result.trades == []
    assert result.income == []
    assert [error.line for error in result.errors] == [0]


def test_huge_shared_strings_member_is_not_a_safe_zip() -> None:
    # O openpyxl grava strings embutidas; o Excel de verdade usa xl/sharedStrings.xml.
    noise = os.urandom(xlsx.MAX_SHARED_STRINGS_BYTES + 1)  # não comprime: passa da razão
    buffer = io.BytesIO(workbook_bytes(NEGOCIACAO))
    with zipfile.ZipFile(buffer, "a", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/sharedStrings.xml", noise)

    assert xlsx.is_safe_zip(buffer.getvalue()) is False


def test_long_number_text_is_rejected_before_parsing() -> None:
    with pytest.raises(RowError):
        parse_decimal("1" * 10_000, decimal_comma=True)
