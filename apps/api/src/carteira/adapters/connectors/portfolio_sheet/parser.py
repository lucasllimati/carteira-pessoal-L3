"""Lê a planilha de compras e vendas editada pela pessoa (Excel ou CSV).

Mesmas colunas e tolerâncias do modelo CSV (`template_csv`) mais `id`, opcional em cada
linha: vazio quer dizer lançamento novo. Uma linha inválida vira erro e as outras seguem.
"""

import csv
import io
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from openpyxl import load_workbook

from carteira.adapters.connectors.base import (
    ParseError,
    RowError,
    normalize_label,
    parse_date,
    parse_decimal,
    parse_side,
    parse_ticker,
)
from carteira.adapters.connectors.template_csv.parser import REQUIRED_COLUMNS, decode_text
from carteira.adapters.connectors.xlsx import (
    INVALID_FILE,
    MAX_COLUMNS,
    MAX_SCANNED_ROWS,
    READ_ERRORS,
    first_row_labels,
    is_safe_zip,
    reject_oversized,
    scan_rows,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade
from carteira.domain.money import Currency, Money

ID_COLUMN = "id"
_ZIP_MAGIC = b"PK\x03\x04"
_HEADER_BYTES = 64 * 1024
MAX_LINE_ERRORS = 200


@dataclass(frozen=True, slots=True)
class SheetRow:
    line: int
    trade: Trade
    row_id: uuid.UUID | None


@dataclass(slots=True)
class SheetFile:
    rows: list[SheetRow] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)  # as primeiras
    error_total: int = 0
    has_ids: bool = False

    def add_error(self, line: int, message: str) -> None:
        self.error_total += 1
        if len(self.errors) < MAX_LINE_ERRORS:
            self.errors.append(ParseError(line, message))


def is_portfolio_sheet(filename: str, content: bytes) -> bool:
    """É a planilha que o app gera? No CSV, o `id` a separa do modelo de importação; no
    Excel, as colunas bastam (os relatórios da B3 têm outras)."""
    if content.startswith(_ZIP_MAGIC):
        return set(REQUIRED_COLUMNS).issubset(first_row_labels(content) or [])
    if not filename.lower().endswith((".csv", ".txt")):
        return False
    # Corta na quebra de linha, que é um byte só: nenhum acento fica partido.
    head = content[:_HEADER_BYTES].splitlines() or [b""]
    first = decode_text(head[0])
    labels = {normalize_label(cell.strip('"')) for cell in first.split(_delimiter(first))}
    return {*REQUIRED_COLUMNS, ID_COLUMN}.issubset(labels)


def parse_portfolio_sheet(content: bytes) -> SheetFile:
    result = SheetFile()
    try:
        if content.startswith(_ZIP_MAGIC):
            _read_xlsx(content, result)
        else:
            text = decode_text(content)
            delimiter = _delimiter((text.splitlines() or [""])[0])
            reader = csv.reader(io.StringIO(text), delimiter=delimiter)
            _read_rows(reader, result, decimal_comma=delimiter == ";")
    except (csv.Error, *READ_ERRORS):
        # Mensagem genérica: nada do conteúdo do arquivo.
        failed = SheetFile()
        failed.add_error(0, INVALID_FILE)
        return failed
    return result


def _delimiter(first_line: str) -> str:
    return ";" if first_line.count(";") >= first_line.count(",") else ","


def _read_xlsx(content: bytes, result: SheetFile) -> None:
    if not is_safe_zip(content):
        result.add_error(0, INVALID_FILE)
        return
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        _read_rows(scan_rows(workbook.worksheets[0]), result, decimal_comma=None)
    finally:
        workbook.close()


def _read_rows(
    rows: Iterable[Sequence[object]], result: SheetFile, *, decimal_comma: bool | None
) -> None:
    index: dict[str, int] | None = None
    line = 0
    for line, row in enumerate(rows, start=1):
        reject_oversized(row)
        if index is None:
            labels = [normalize_label(str(cell or "")) for cell in row[:MAX_COLUMNS]]
            missing = [name for name in REQUIRED_COLUMNS if name not in labels]
            if missing:
                text = f"Colunas obrigatórias ausentes: {', '.join(missing)}."
                result.add_error(1, text)
                return
            index = {name: position for position, name in enumerate(labels)}
            result.has_ids = ID_COLUMN in index
            continue
        if not any(str(cell or "").strip() for cell in row):
            continue
        try:
            result.rows.append(_to_row(line, row, index, decimal_comma=decimal_comma))
        except (RowError, DomainError) as exc:
            result.add_error(line, str(exc))
    if line >= MAX_SCANNED_ROWS:
        # O leitor do Excel para aqui: o resto não foi lido, então nada pode ser excluído.
        result.add_error(0, "Planilha com linhas demais: as últimas não foram lidas.")
    if index is None:
        result.add_error(1, "Arquivo vazio ou sem cabeçalho.")


def _to_row(
    line: int, row: Sequence[object], index: dict[str, int], *, decimal_comma: bool | None
) -> SheetRow:
    def cell(name: str, default: str = "") -> object:
        position = index.get(name)
        value = row[position] if position is not None and position < len(row) else None
        if isinstance(value, str):
            value = value.strip()
        return default if value is None or value == "" else value

    def decimal(name: str, default: str = "") -> Money:
        raw = cell(name, default)
        # Texto dentro do Excel: a vírgula diz se o formato é o brasileiro.
        comma = "," in str(raw) if decimal_comma is None else decimal_comma
        return Money(parse_decimal(raw, decimal_comma=comma), currency)

    try:
        currency = Currency(str(cell("moeda", "BRL")).upper())
    except ValueError:
        raise RowError("Moeda deve ser BRL ou USD.") from None
    raw_id = str(cell(ID_COLUMN))
    try:
        row_id = uuid.UUID(raw_id) if raw_id else None
    except ValueError:
        raise RowError("A coluna id foi alterada. Deixe vazia para criar um novo.") from None
    return SheetRow(
        line=line,
        row_id=row_id,
        trade=Trade(
            trade_date=parse_date(cell("data")),
            ticker=parse_ticker(cell("ticker")),
            side=parse_side(cell("operacao")),
            quantity=decimal("quantidade").amount,
            unit_price=decimal("preco"),
            fees=decimal("custos", "0"),
        ),
    )
