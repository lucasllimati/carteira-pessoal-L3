"""Gera a planilha da carteira que a pessoa edita e envia de volta: Excel com compras e
vendas numa aba e proventos na outra, ou CSV só com as compras e vendas.

As colunas são as do modelo CSV mais `id`, que diz qual lançamento cada linha é. Os textos
vêm de campos já validados (código do ativo sem `=`, `+` ou `@`), então nenhuma célula
vira fórmula ao abrir.
"""

import csv
import io
import uuid
from collections.abc import Iterable, Sequence
from datetime import date, datetime, time
from decimal import Decimal
from typing import cast

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet._write_only import WriteOnlyWorksheet

from carteira.adapters.connectors.portfolio_sheet.income import INCOME_COLUMNS, INCOME_TITLE
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import Trade, TradeSide

COLUMNS = ("data", "ticker", "operacao", "quantidade", "preco", "custos", "moeda", "id")
SIDE_LABEL = {TradeSide.BUY: "compra", TradeSide.SELL: "venda"}
SHEET_TITLE = "Compras e vendas"
# O Excel guarda 15 algarismos; número maior vai como texto para não perder casas.
EXCEL_DIGITS = 15
_WIDTHS = (12, 12, 11, 14, 14, 11, 8, 38)
_INCOME_WIDTHS = (12, 12, 12, 12, 15, 14, 14, 8, 38)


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


def _tab(
    workbook: Workbook, title: str, columns: Sequence[str], widths: Sequence[int]
) -> WriteOnlyWorksheet:
    sheet = workbook.create_sheet(title)
    sheet.freeze_panes = "A2"
    for position, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(position)].width = width
    header = []
    for name in columns:
        cell = WriteOnlyCell(sheet, value=name)
        cell.font = Font(bold=True)
        header.append(cell)
    sheet.append(header)
    return cast(WriteOnlyWorksheet, sheet)


def _day(sheet: WriteOnlyWorksheet, value: date | None) -> object:
    if value is None:
        return None
    cell = WriteOnlyCell(sheet, value=datetime.combine(value, time()))
    cell.number_format = "DD/MM/YYYY"
    return cell


def sheet_xlsx(
    trades: Iterable[tuple[uuid.UUID, Trade]], income: Iterable[tuple[uuid.UUID, IncomeEvent]]
) -> bytes:
    """Uma aba de compras e vendas e outra de proventos."""
    workbook = Workbook(write_only=True)
    sheet = _tab(workbook, SHEET_TITLE, COLUMNS, _WIDTHS)
    for row_id, trade in trades:
        sheet.append(
            [
                _day(sheet, trade.trade_date),
                trade.ticker,
                SIDE_LABEL[trade.side],
                _number(trade.quantity),
                _number(trade.unit_price.amount),
                _number(trade.fees.amount),
                trade.unit_price.currency.value,
                str(row_id),
            ]
        )
    sheet = _tab(workbook, INCOME_TITLE, INCOME_COLUMNS, _INCOME_WIDTHS)
    for row_id, event in income:
        sheet.append(
            [
                _day(sheet, event.pay_date),
                _day(sheet, event.ex_date),
                event.ticker,
                event.kind.value,
                _number(event.per_share) if event.per_share is not None else None,
                _number(event.quantity) if event.quantity is not None else None,
                _number(event.amount.amount),
                event.amount.currency.value,
                str(row_id),
            ]
        )
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
