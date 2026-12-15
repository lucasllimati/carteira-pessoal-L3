"""Gera a planilha de compras e vendas (Excel ou CSV) que a pessoa edita e envia de volta.

As colunas são as do modelo CSV mais `id`, que diz qual lançamento cada linha é. Os textos
vêm de campos já validados (código do ativo sem `=`, `+` ou `@`), então nenhuma célula
vira fórmula ao abrir.
"""

import csv
import io
import uuid
from collections.abc import Iterable
from datetime import datetime, time
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font

from carteira.domain.ledger import Trade, TradeSide

COLUMNS = ("data", "ticker", "operacao", "quantidade", "preco", "custos", "moeda", "id")
SIDE_LABEL = {TradeSide.BUY: "compra", TradeSide.SELL: "venda"}
SHEET_TITLE = "Compras e vendas"
# O Excel guarda 15 algarismos; número maior vai como texto para não perder casas.
EXCEL_DIGITS = 15
_WIDTHS = {"A": 12, "B": 12, "C": 11, "D": 14, "E": 14, "F": 11, "G": 8, "H": 38}


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def sheet_csv(rows: Iterable[tuple[uuid.UUID, Trade]]) -> bytes:
    """CSV do Excel brasileiro: `;`, vírgula decimal, DD/MM/AAAA e BOM (acentos certos)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for row_id, trade in rows:
        writer.writerow(
            (
                f"{trade.trade_date:%d/%m/%Y}",
                trade.ticker,
                SIDE_LABEL[trade.side],
                _plain(trade.quantity).replace(".", ","),
                _plain(trade.unit_price.amount).replace(".", ","),
                _plain(trade.fees.amount).replace(".", ","),
                trade.unit_price.currency.value,
                str(row_id),
            )
        )
    return buffer.getvalue().encode("utf-8-sig")


def _number(value: Decimal) -> Decimal | str:
    text = _plain(value)
    if len(text.replace(".", "").strip("0")) > EXCEL_DIGITS:
        return text.replace(".", ",")
    return Decimal(text)


def sheet_xlsx(rows: Iterable[tuple[uuid.UUID, Trade]]) -> bytes:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(SHEET_TITLE)
    sheet.freeze_panes = "A2"
    for column, width in _WIDTHS.items():
        sheet.column_dimensions[column].width = width
    header = []
    for name in COLUMNS:
        cell = WriteOnlyCell(sheet, value=name)
        cell.font = Font(bold=True)
        header.append(cell)
    sheet.append(header)
    for row_id, trade in rows:
        day = WriteOnlyCell(sheet, value=datetime.combine(trade.trade_date, time()))
        day.number_format = "DD/MM/YYYY"
        sheet.append(
            [
                day,
                trade.ticker,
                SIDE_LABEL[trade.side],
                _number(trade.quantity),
                _number(trade.unit_price.amount),
                _number(trade.fees.amount),
                trade.unit_price.currency.value,
                str(row_id),
            ]
        )
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
