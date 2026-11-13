"""Leitor do Excel de Negociação da Área do Investidor B3.

A B3 não informa custos (corretagem/emolumentos): os lançamentos entram com custo
zero até existir o leitor de notas de corretagem (ADR 0002). Tickers do mercado
fracionário (`ITSA4F`) são unificados com o lote padrão (`ITSA4`).
O XML interno do .xlsx é lido com `defusedxml` (instalado; o openpyxl o usa sozinho).
"""

import io
import zipfile
from collections.abc import Sequence

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from carteira.adapters.connectors.base import (
    ParseError,
    ParseResult,
    RowError,
    normalize_label,
    parse_date,
    parse_decimal,
    parse_side,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade
from carteira.domain.money import Currency, Money

COLUMNS = {
    "date": "Data do Negócio",
    "side": "Tipo de Movimentação",
    "market": "Mercado",
    "ticker": "Código de Negociação",
    "quantity": "Quantidade",
    "price": "Preço",
}
_FRACTIONAL_MARKET = "fracionario"


def parse_b3_negociacao(content: bytes) -> ParseResult:
    result = ParseResult()
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError, ValueError):
        result.errors.append(ParseError(0, "Arquivo Excel inválido ou corrompido."))
        return result

    try:
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        header = [normalize_label(str(cell or "")) for cell in next(rows, ())]
        missing = [label for label in COLUMNS.values() if normalize_label(label) not in header]
        if missing:
            result.errors.append(ParseError(1, f"Colunas da B3 ausentes: {', '.join(missing)}."))
            return result
        index = {key: header.index(normalize_label(label)) for key, label in COLUMNS.items()}
        for line_number, row in enumerate(rows, start=2):
            if not any(cell not in (None, "") for cell in row):
                continue
            try:
                result.trades.append(_to_trade(row, index))
            except (RowError, DomainError) as exc:
                result.errors.append(ParseError(line_number, str(exc)))
    finally:
        workbook.close()
    return result


def _to_trade(row: Sequence[object], index: dict[str, int]) -> Trade:
    def cell(key: str) -> object:
        position = index[key]
        return row[position] if position < len(row) else None

    ticker = str(cell("ticker") or "").strip().upper()
    if _FRACTIONAL_MARKET in normalize_label(str(cell("market") or "")) and ticker.endswith("F"):
        ticker = ticker[:-1]
    price = parse_decimal(cell("price"), decimal_comma=True)
    return Trade(
        trade_date=parse_date(cell("date")),
        ticker=ticker,
        side=parse_side(cell("side")),
        quantity=parse_decimal(cell("quantity"), decimal_comma=True),
        unit_price=Money(price, Currency.BRL),
        fees=Money.zero(Currency.BRL),
    )
