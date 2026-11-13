"""Leitor do Excel de Negociação da Área do Investidor B3.

A B3 não informa custos (corretagem/emolumentos): os lançamentos entram com custo
zero até existir o leitor de notas de corretagem (ADR 0002). Tickers do mercado
fracionário (`ITSA4F`) são unificados com o lote padrão (`ITSA4`).

Defesas contra arquivo hostil: o zip é inspecionado antes de abrir (tamanho
descomprimido, taxa de compressão, número de membros), o XML é lido com
`defusedxml` (o openpyxl o usa sozinho quando instalado), linhas e colunas lidas
são limitadas, e qualquer falha de leitura vira um erro genérico de arquivo, sem
repassar trechos do conteúdo.
"""

import io
import zipfile
import zlib
from collections.abc import Sequence
from xml.etree.ElementTree import ParseError as XmlParseError

from defusedxml import DefusedXmlException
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
    parse_ticker,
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
MAX_ROWS = 50_000
MAX_COLUMNS = 40
MAX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
MAX_ZIP_MEMBERS = 200
_FRACTIONAL_MARKET = "fracionario"
_INVALID_FILE = "Arquivo Excel inválido, corrompido ou grande demais."
_READ_ERRORS = (
    InvalidFileException,
    zipfile.BadZipFile,
    zlib.error,
    XmlParseError,
    DefusedXmlException,
    KeyError,
    OSError,
    EOFError,
    ValueError,
    ArithmeticError,
    TypeError,
    IndexError,
)


def parse_b3_negociacao(content: bytes) -> ParseResult:
    result = ParseResult()
    if not _is_safe_zip(content):
        result.errors.append(ParseError(0, _INVALID_FILE))
        return result
    try:
        _read_workbook(content, result)
    except _READ_ERRORS:
        # Falha no meio da leitura: descarta tudo para não mostrar carteira parcial.
        result.trades.clear()
        result.errors[:] = [ParseError(0, _INVALID_FILE)]
    return result


def _is_safe_zip(content: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return False
    total = sum(member.file_size for member in members)
    compressed = sum(member.compress_size for member in members) or 1
    return (
        len(members) <= MAX_ZIP_MEMBERS
        and total <= MAX_UNCOMPRESSED_BYTES
        and total / compressed <= MAX_COMPRESSION_RATIO
    )


def _read_workbook(content: bytes, result: ParseResult) -> None:
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True)
        header = [normalize_label(str(cell or "")) for cell in next(rows, ())]
        missing = [label for label in COLUMNS.values() if normalize_label(label) not in header]
        if missing:
            result.errors.append(ParseError(1, f"Colunas da B3 ausentes: {', '.join(missing)}."))
            return
        index = {key: header.index(normalize_label(label)) for key, label in COLUMNS.items()}
        read = 0
        for line_number, row in enumerate(rows, start=2):
            if not any(cell not in (None, "") for cell in row):
                continue
            if read >= MAX_ROWS:
                result.errors.append(
                    ParseError(
                        0, f"Arquivo com mais de {MAX_ROWS} linhas; o restante foi ignorado."
                    )
                )
                return
            read += 1
            try:
                result.trades.append(_to_trade(row, index))
            except (RowError, DomainError) as exc:
                result.errors.append(ParseError(line_number, str(exc)))
    finally:
        workbook.close()


def _to_trade(row: Sequence[object], index: dict[str, int]) -> Trade:
    def cell(key: str) -> object:
        position = index[key]
        return row[position] if position < len(row) else None

    raw_ticker = str(cell("ticker") or "").strip().upper()
    if _FRACTIONAL_MARKET in normalize_label(str(cell("market") or "")) and raw_ticker.endswith(
        "F"
    ):
        raw_ticker = raw_ticker[:-1]
    price = parse_decimal(cell("price"), decimal_comma=True)
    return Trade(
        trade_date=parse_date(cell("date")),
        ticker=parse_ticker(raw_ticker),
        side=parse_side(cell("side")),
        quantity=parse_decimal(cell("quantity"), decimal_comma=True),
        unit_price=Money(price, Currency.BRL),
        fees=Money.zero(Currency.BRL),
    )
