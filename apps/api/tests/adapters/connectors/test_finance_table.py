"""Planilha de extrato ou fatura (CSV/XLSX) com colunas mapeadas: golden files sintéticos,
modelos prontos e arquivo hostil."""

import io
import json
import time
from datetime import date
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


def _xlsx(rows: list[list[object]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_real_date_and_float_cells_from_excel() -> None:
    content = _xlsx([["Data", "Descrição", "Valor"], [date(2026, 11, 3), "Mercado", 0.1 + 0.2]])

    table = read_table(content)
    items, errors = apply_mapping(
        table, TableMapping(date="Data", description="Descrição", amount="Valor")
    )

    assert [(str(t.posted), str(t.amount)) for t in items] == [("2026-11-03", "0.30")]
    assert errors == []


def test_a_row_longer_than_the_header_is_cut() -> None:
    table = read_table(b"Data;Descricao;Valor\n03/11/2026;Mercado;-1,00;\n")

    items, _ = apply_mapping(
        table, TableMapping(date="Data", description="Descricao", amount="Valor")
    )

    assert [str(t.amount) for t in items] == ["-1.00"]


def test_too_many_filled_rows_is_refused_not_truncated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("carteira.adapters.connectors.finance_table.parser.MAX_TRANSACTIONS", 3)
    rows = "\n".join(f"0{i}/11/2026;x;-1,00\n;;" for i in range(1, 6))

    with pytest.raises(TableFileError):
        read_table(f"Data;Descricao;Valor\n{rows}\n".encode())


def test_a_spreadsheet_that_repeats_a_long_text_stops_early() -> None:
    """Caso hostil: muitas células com o mesmo texto longo (barato no zip, caro de limpar)."""
    content = _xlsx([["a", "b"], *[["x" * 250] * 40 for _ in range(3000)]])
    started = time.perf_counter()

    with pytest.raises(TableFileError):
        read_table(content)

    assert time.perf_counter() - started < 5


def test_credit_is_always_income_and_invert_needs_a_single_column() -> None:
    table = read_table(b"Data;Desc;Deb;Cred\n03/11/2026;Pix;;-50,00\n04/11/2026;Luz;-10,00;\n")
    split = TableMapping(date="Data", description="Desc", debit="Deb", credit="Cred", invert=True)

    items, _ = apply_mapping(table, split)

    assert [str(t.amount) for t in items] == ["50.00", "-10.00"]
