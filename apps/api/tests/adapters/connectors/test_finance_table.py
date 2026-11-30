"""Planilha de extrato ou fatura (CSV/XLSX) com colunas mapeadas: golden files sintéticos,
modelos prontos e arquivo hostil."""

import io
import json
from pathlib import Path

import pytest
from openpyxl import Workbook

from carteira.adapters.connectors.finance_table.parser import (
    TableFileError,
    TableMapping,
    apply_mapping,
    guess_mapping,
    read_table,
)

FIXTURES = Path(__file__).parents[2] / "fixtures" / "finance_table"


@pytest.mark.parametrize("name", ["nubank-cartao", "nubank-conta", "banco-colunas"])
def test_golden_files(name: str) -> None:
    table = read_table((FIXTURES / f"{name}.csv").read_bytes())
    expected = json.loads((FIXTURES / f"{name}.expected.json").read_text(encoding="utf-8"))
    mapping = (
        guess_mapping(table.headers)
        if expected["mapping"] == "auto"
        else TableMapping(**expected["mapping"])
    )
    assert mapping is not None

    items, errors = apply_mapping(table, mapping)

    assert [
        {
            "fitid": t.fitid,
            "posted": t.posted.isoformat(),
            "amount": str(t.amount),
            "description": t.description,
        }
        for t in items
    ] == expected["transactions"]
    assert [e.line for e in errors] == expected["errors"]


def test_an_unknown_header_has_no_ready_mapping() -> None:
    assert guess_mapping(["Quando", "O que", "Quanto"]) is None


def test_xlsx_is_read_with_dates_as_cells() -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(["Data", "Descrição", "Valor"])
    sheet.append(["03/11/2026", "Mercado", -10.5])
    buffer = io.BytesIO()
    workbook.save(buffer)

    table = read_table(buffer.getvalue())
    items, errors = apply_mapping(
        table, TableMapping(date="Data", description="Descrição", amount="Valor")
    )

    assert [(str(t.posted), str(t.amount)) for t in items] == [("2026-11-03", "-10.50")]
    assert errors == []


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"\n\n",
        b"a;a\n1;2\n",  # cabeçalho repetido
        b"PK\x03\x04 nao e um zip",
        ("x;" + "y" * 1000 + "\n1;2\n").encode(),  # célula grande demais
    ],
)
def test_unreadable_tables_are_a_file_error(content: bytes) -> None:
    with pytest.raises(TableFileError):
        read_table(content)


def test_a_mapping_with_missing_columns_is_a_file_error() -> None:
    table = read_table(b"Data;Valor\n01/11/2026;1,00\n")

    with pytest.raises(TableFileError):
        apply_mapping(table, TableMapping(date="Data", description="Histórico", amount="Valor"))
