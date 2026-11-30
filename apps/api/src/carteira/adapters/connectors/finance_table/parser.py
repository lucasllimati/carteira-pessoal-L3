"""Extrato ou fatura em planilha (CSV ou XLSX) com as colunas escolhidas pela pessoa.

- `read_table`: cabeçalho e linhas como texto. CSV em UTF-8 (com ou sem BOM) ou
  Windows-1252, separado por `;`, `,` ou tabulação; XLSX com as defesas de `xlsx.py`
  (zip inspecionado, XML seguro, linhas e células limitadas).
- `TableMapping`: qual coluna é a data, a descrição, o valor (ou débito e crédito) e,
  se houver, um identificador único da linha; formato da data; se o valor vem positivo
  para gasto (faturas de cartão costumam vir assim) e precisa trocar o sinal.
- `apply_mapping`: as linhas no mesmo formato do OFX (`OfxTransaction`), com erros por
  linha; o resto do caminho (prévia, chaves, regras) é o mesmo.
- `guess_mapping`: modelos prontos para formatos conhecidos (Nubank conta e cartão).
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from itertools import islice

from openpyxl import load_workbook

from carteira.adapters.connectors.base import (
    ParseError,
    RowError,
    clean_cell_text,
    normalize_label,
)
from carteira.adapters.connectors.ofx.parser import (
    MAX_DESCRIPTION,
    MAX_TRANSACTIONS,
    OfxTransaction,
    parse_money,
)
from carteira.adapters.connectors.xlsx import (
    MAX_CELL_CHARS,
    MAX_COLUMNS,
    READ_ERRORS,
    is_safe_zip,
    scan_rows,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import require_business_date

_ZIP = b"PK\x03\x04"
_DATE_FORMATS = {"dmy": ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"), "ymd": ("%Y-%m-%d", "%Y/%m/%d")}


class TableFileError(ValueError):
    """Não é uma planilha legível (ou passa dos limites)."""


@dataclass(frozen=True, slots=True)
class Table:
    headers: list[str]
    rows: list[list[str]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class TableMapping:
    date: str
    description: str
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None
    identifier: str | None = None
    date_format: str = "dmy"
    invert: bool = False  # gasto vem positivo (fatura de cartão): troca o sinal

    def columns(self) -> list[str]:
        named = [self.date, self.description, self.amount, self.debit, self.credit]
        return [name for name in [*named, self.identifier] if name]


def _cell(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = "" if value is None else str(value)
    if len(text) > MAX_CELL_CHARS:
        raise TableFileError
    return clean_cell_text(text)


def _xlsx(content: bytes) -> Table:
    if not is_safe_zip(content):
        raise TableFileError
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            rows = [[_cell(value) for value in row] for row in scan_rows(workbook.worksheets[0])]
        finally:
            workbook.close()
    except READ_ERRORS:
        raise TableFileError from None
    return _table(rows)


def _csv(content: bytes) -> Table:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    first = text.split("\n", 1)[0]
    delimiter = max((";", ",", "\t"), key=first.count)
    try:
        rows = [
            [_cell(value) for value in row[:MAX_COLUMNS]]
            for row in islice(
                csv.reader(io.StringIO(text), delimiter=delimiter), MAX_TRANSACTIONS + 2
            )
        ]
    except csv.Error:
        raise TableFileError from None
    return _table(rows)


def _table(rows: list[list[str]]) -> Table:
    filled = [row for row in rows if any(cell for cell in row)]
    if len(filled) < 1 or len(filled) > MAX_TRANSACTIONS + 1:
        raise TableFileError
    headers = [cell or f"Coluna {index + 1}" for index, cell in enumerate(filled[0])]
    if len(set(headers)) != len(headers):
        raise TableFileError
    return Table(headers, [row + [""] * (len(headers) - len(row)) for row in filled[1:]])


def read_table(content: bytes) -> Table:
    """CSV ou XLSX pelo conteúdo (o nome do arquivo não decide nada)."""
    return _xlsx(content) if content.startswith(_ZIP) else _csv(content)


def _date(raw: str, fmt: str) -> date:
    text = raw.strip()[:10]
    for pattern in _DATE_FORMATS.get(fmt, ()):
        try:
            day = datetime.strptime(text, pattern).date()  # noqa: DTZ007 - só a data
            require_business_date(day, "data")
        except (ValueError, DomainError):
            continue
        return day
    raise RowError("Data inválida na linha.")


def _amount(row: dict[str, str], mapping: TableMapping) -> Decimal:
    if mapping.amount:
        value = parse_money(row.get(mapping.amount))
    else:
        debit = row.get(mapping.debit or "", "").strip()
        credit = row.get(mapping.credit or "", "").strip()
        income = parse_money(credit) if credit else Decimal(0)
        spent = abs(parse_money(debit)) if debit else Decimal(0)
        value = income - spent
    value = -value if mapping.invert else value
    if value == 0:
        raise RowError("Linha com valor zero.")
    return value


def apply_mapping(
    table: Table, mapping: TableMapping
) -> tuple[list[OfxTransaction], list[ParseError]]:
    missing = [name for name in mapping.columns() if name not in table.headers]
    if missing or not (mapping.amount or (mapping.debit and mapping.credit)):
        raise TableFileError
    items: list[OfxTransaction] = []
    errors: list[ParseError] = []
    for number, values in enumerate(table.rows, start=2):  # linha 1 = cabeçalho
        row = dict(zip(table.headers, values, strict=True))
        try:
            amount = _amount(row, mapping)
            items.append(
                OfxTransaction(
                    fitid=(row.get(mapping.identifier, "") or None) if mapping.identifier else None,
                    posted=_date(row.get(mapping.date, ""), mapping.date_format),
                    amount=amount,
                    description=row.get(mapping.description, "")[:MAX_DESCRIPTION].strip(),
                    kind="",
                )
            )
        except RowError as exc:
            errors.append(ParseError(number, str(exc)))
    return items, errors


# Formatos conhecidos (cabeçalho exato, comparado sem maiúsculas e acentos).
_PRESETS: list[tuple[list[str], TableMapping]] = [
    (  # Nubank, fatura do cartão: compra positiva, data AAAA-MM-DD
        ["date", "title", "amount"],
        TableMapping(
            date="date", description="title", amount="amount", date_format="ymd", invert=True
        ),
    ),
    (  # Nubank, extrato da conta: valor com sinal, identificador único por linha
        ["data", "valor", "identificador", "descricao"],
        TableMapping(
            date="Data",
            description="Descrição",
            amount="Valor",
            identifier="Identificador",
            date_format="dmy",
        ),
    ),
]


def guess_mapping(headers: list[str]) -> TableMapping | None:
    """O modelo pronto cujo cabeçalho é este (com os nomes reais das colunas)."""
    plain = [normalize_label(h) for h in headers]
    for expected, mapping in _PRESETS:
        if plain == expected:
            real = dict(zip(plain, headers, strict=True))
            return TableMapping(
                date=real[normalize_label(mapping.date)],
                description=real[normalize_label(mapping.description)],
                amount=real[normalize_label(mapping.amount)] if mapping.amount else None,
                identifier=real[normalize_label(mapping.identifier)]
                if mapping.identifier
                else None,
                date_format=mapping.date_format,
                invert=mapping.invert,
            )
    return None
