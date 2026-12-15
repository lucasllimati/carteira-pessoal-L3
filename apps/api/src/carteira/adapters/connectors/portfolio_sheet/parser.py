"""Lê a planilha da carteira editada pela pessoa: Excel (compras e vendas, e proventos na
segunda aba) ou CSV (só compras e vendas).

Mesmas colunas e tolerâncias do modelo CSV (`template_csv`) mais `id`, opcional em cada
linha: vazio quer dizer lançamento novo. Aba que não está no arquivo é `None`: quem chama
não compara nem dá nada dela como ausente.
"""

import csv
import io
from collections.abc import Iterable
from dataclasses import dataclass

from openpyxl import load_workbook

from carteira.adapters.connectors.base import normalize_label, parse_date, parse_side, parse_ticker
from carteira.adapters.connectors.portfolio_sheet.income import (
    INCOME_REQUIRED,
    INCOME_TITLE,
    SheetIncome,
    to_income,
)
from carteira.adapters.connectors.portfolio_sheet.tab import (
    ID_COLUMN,
    Cells,
    SheetTab,
    labels_of,
    read_tab,
)
from carteira.adapters.connectors.template_csv.parser import REQUIRED_COLUMNS, decode_text
from carteira.adapters.connectors.xlsx import (
    INVALID_FILE,
    MAX_COLUMNS,
    READ_ERRORS,
    first_row_labels,
    is_safe_zip,
    reject_oversized,
    scan_rows,
)
from carteira.domain.ledger import Trade
from carteira.domain.money import Money

_ZIP_MAGIC = b"PK\x03\x04"
_HEADER_BYTES = 64 * 1024
_MAX_TABS = 10  # abas em que se procura o cabeçalho


@dataclass(frozen=True, slots=True)
class PortfolioSheet:
    trades: SheetTab[Trade] | None
    income: SheetTab[SheetIncome] | None


def is_portfolio_sheet(filename: str, content: bytes) -> bool:
    """É a planilha que o app gera? No CSV, o `id` a separa do modelo de importação; no
    Excel, as colunas bastam (os relatórios da B3 têm outras)."""
    if content.startswith(_ZIP_MAGIC):
        labels = set(first_row_labels(content) or [])
        return labels.issuperset(REQUIRED_COLUMNS) or labels.issuperset(INCOME_REQUIRED)
    if not filename.lower().endswith((".csv", ".txt")):
        return False
    # Corta na quebra de linha, que é um byte só: nenhum acento fica partido.
    head = content[:_HEADER_BYTES].splitlines() or [b""]
    first = decode_text(head[0])
    names = {normalize_label(cell.strip('"')) for cell in first.split(_delimiter(first))}
    return {*REQUIRED_COLUMNS, ID_COLUMN}.issubset(names)


def parse_portfolio_sheet(content: bytes) -> PortfolioSheet:
    try:
        if content.startswith(_ZIP_MAGIC):
            return _read_xlsx(content) if is_safe_zip(content) else _unreadable()
        text = decode_text(content)
        delimiter = _delimiter((text.splitlines() or [""])[0])
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        trades = read_tab(reader, REQUIRED_COLUMNS, _to_trade, decimal_comma=delimiter == ";")
        return PortfolioSheet(trades, None)
    except (csv.Error, *READ_ERRORS):
        return _unreadable()


def _unreadable() -> PortfolioSheet:
    # Mensagem genérica: nada do conteúdo do arquivo.
    failed = SheetTab[Trade]()
    failed.add_error(0, INVALID_FILE)
    return PortfolioSheet(failed, None)


def _delimiter(first_line: str) -> str:
    return ";" if first_line.count(";") >= first_line.count(",") else ","


def _read_xlsx(content: bytes) -> PortfolioSheet:
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        tabs = []
        for sheet in workbook.worksheets[:_MAX_TABS]:
            first = next(sheet.iter_rows(max_row=1, max_col=MAX_COLUMNS, values_only=True), ())
            reject_oversized(first)
            tabs.append((sheet, set(labels_of(first))))
        # Pelo cabeçalho (a pessoa pode renomear ou trocar a ordem); depois, pelo nome.
        income = next((tab for tab in tabs if tab[1].issuperset(INCOME_REQUIRED)), None) or next(
            (tab for tab in tabs if normalize_label(tab[0].title) == INCOME_TITLE.lower()), None
        )
        others = [tab for tab in tabs if tab is not income]
        trades = next(
            (tab for tab in others if tab[1].issuperset(REQUIRED_COLUMNS)),
            others[0] if others else None,
        )
        result = PortfolioSheet(
            trades=read_tab(scan_rows(trades[0]), REQUIRED_COLUMNS, _to_trade, decimal_comma=None)
            if trades
            else None,
            income=read_tab(scan_rows(income[0]), INCOME_REQUIRED, to_income, decimal_comma=None)
            if income
            else None,
        )
        # Só uma de cada é lida: o que está na outra não pode parecer tirado da planilha.
        if result.trades and _repeated(tabs, REQUIRED_COLUMNS):
            result.trades.add_error(0, "Há mais de uma aba de compras e vendas: junte numa só.")
        if result.income and _repeated(tabs, INCOME_REQUIRED):
            result.income.add_error(0, "Há mais de uma aba de proventos: junte numa só.")
        return result
    finally:
        workbook.close()


def _repeated(tabs: Iterable[tuple[object, set[str]]], required: Iterable[str]) -> bool:
    return sum(labels.issuperset(required) for _, labels in tabs) > 1


def _to_trade(cells: Cells) -> Trade:
    currency = cells.currency()
    return Trade(
        trade_date=parse_date(cells.get("data")),
        ticker=parse_ticker(cells.get("ticker")),
        side=parse_side(cells.get("operacao")),
        quantity=cells.decimal("quantidade"),
        unit_price=Money(cells.decimal("preco"), currency),
        fees=Money(cells.decimal("custos", "0"), currency),
    )
