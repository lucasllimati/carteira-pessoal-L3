"""Extrato ou fatura em planilha (CSV ou XLSX) com as colunas escolhidas pela pessoa.

- `read_table`: cabeçalho e linhas como texto. CSV em UTF-8 (com ou sem BOM) ou
  Windows-1252, separado por `;`, `,` ou tabulação; XLSX com as defesas de `xlsx.py`
  (zip inspecionado, XML seguro, linhas e células limitadas).
- `TableMapping`: qual coluna é a data, a descrição, o valor (ou débito e crédito) e,
  se houver, um identificador único da linha; formato da data; se o valor vem positivo
  para gasto (faturas de cartão costumam vir assim) e precisa trocar o sinal.
- Planilha da própria pessoa: também a categoria, a subcategoria, a loja e a parcela dela.
- `apply_mapping`: as linhas no mesmo formato do OFX (`OfxTransaction`), com erros por
  linha; o resto do caminho (prévia, chaves, regras) é o mesmo.
- `guess_mapping`: modelos prontos para formatos conhecidos (Nubank conta e cartão).
"""

import csv
import io
import re
from collections.abc import Iterable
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
from carteira.domain.finance.cards import MAX_INSTALLMENTS, MIN_INSTALLMENTS, read_installment
from carteira.domain.ledger import require_business_date

_ZIP = b"PK\x03\x04"
# Teto de caracteres somados das linhas lidas (2 MB de arquivo não passa disto).
MAX_TOTAL_CHARS = 4_000_000
_FLOAT_NOISE = 1e-9
MAX_NAME = 40
MAX_TITLE = 80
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
    invert: bool = False  # gasto vem positivo (fatura de cartão): troca o sinal (só com a
    # coluna única de valor; com débito e crédito o lado já vem da coluna)
    # A planilha da própria pessoa: o que ela já anotou de cada compra.
    category: str | None = None
    subcategory: str | None = None
    title: str | None = None  # a loja ou o nome da compra
    installment: str | None = None  # "5/10", "5 de 10" ou só o número
    installments: str | None = None  # o total, quando está em outra coluna

    @property
    def is_history(self) -> bool:
        return bool(self.category or self.title)

    def columns(self) -> list[str]:
        named = [self.date, self.description, self.amount, self.debit, self.credit]
        mine = [self.category, self.subcategory, self.title, self.installment, self.installments]
        return [name for name in [*named, self.identifier, *mine] if name]


def _raw(value: object) -> str:
    """O texto da célula, sem limpar ainda (a limpeza só roda nas linhas aceitas)."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and abs(value - round(value, 2)) < _FLOAT_NOISE:
        return format(round(value, 2), "f")  # 0.1 + 0.2 do Excel vira 0.30
    return "" if value is None else str(value)


class _Budget:
    """Conta linhas preenchidas e caracteres enquanto lê: passou do teto, para na hora
    (um arquivo que repete um texto longo é barato de mandar e caro de limpar)."""

    def __init__(self) -> None:
        self.rows: list[list[str]] = []
        self.chars = 0

    def add(self, values: Iterable[object]) -> None:
        cells = [_raw(value) for value in islice(values, MAX_COLUMNS)]
        if not any(cell.strip() for cell in cells):
            return
        self.chars += sum(len(cell) for cell in cells)
        if (
            len(self.rows) > MAX_TRANSACTIONS
            or self.chars > MAX_TOTAL_CHARS
            or any(len(cell) > MAX_CELL_CHARS for cell in cells)
        ):
            raise TableFileError
        self.rows.append(cells)


def _xlsx(content: bytes) -> Table:
    if not is_safe_zip(content):
        raise TableFileError
    budget = _Budget()
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            for row in scan_rows(workbook.worksheets[0]):
                budget.add(row)
        finally:
            workbook.close()
    except READ_ERRORS:
        raise TableFileError from None
    return _table(budget.rows)


def _csv(content: bytes) -> Table:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    first = text.split("\n", 1)[0]
    delimiter = max((";", ",", "\t"), key=first.count)
    budget = _Budget()
    try:
        for row in csv.reader(io.StringIO(text), delimiter=delimiter):
            budget.add(row)
    except csv.Error:
        raise TableFileError from None
    return _table(budget.rows)


def _table(rows: list[list[str]]) -> Table:
    """Cabeçalho e linhas limpos; linha mais curta que o cabeçalho é completada e a mais
    longa (delimitador no fim) é cortada."""
    if not rows:
        raise TableFileError
    cleaned = [[clean_cell_text(cell) for cell in row] for row in rows]
    headers = [cell or f"Coluna {index + 1}" for index, cell in enumerate(cleaned[0])]
    if len(set(headers)) != len(headers):
        raise TableFileError
    width = len(headers)
    return Table(headers, [(row + [""] * width)[:width] for row in cleaned[1:]])


def read_table(content: bytes) -> Table:
    """CSV ou XLSX pelo conteúdo (o nome do arquivo não decide nada)."""
    return _xlsx(content) if content.startswith(_ZIP) else _csv(content)


def _date(raw: str, fmt: str) -> date:
    """No formato escolhido; AAAA-MM-DD também vale sempre (data de verdade no Excel)."""
    text = raw.strip()[:10]
    for pattern in (*_DATE_FORMATS.get(fmt, ()), "%Y-%m-%d"):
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
        # Colunas separadas já dizem o lado: o sinal escrito na planilha não importa.
        income = abs(parse_money(credit)) if credit else Decimal(0)
        spent = abs(parse_money(debit)) if debit else Decimal(0)
        return _nonzero(income - spent)
    return _nonzero(-value if mapping.invert else value)


def _nonzero(value: Decimal) -> Decimal:
    if value == 0:
        raise RowError("Linha com valor zero.")
    return value


def _installment(row: dict[str, str], mapping: TableMapping) -> str:
    """ " PARCELA 5/10", ou vazio. O Excel vira "5/10" em 5 de outubro: volta a ser parcela."""
    raw = row.get(mapping.installment or "", "").strip()
    total = row.get(mapping.installments or "", "").strip()
    as_date = re.fullmatch(r"\d{4}-(\d{2})-(\d{2})", raw)
    if as_date:
        number, count = int(as_date[2]), int(as_date[1])
    else:
        found = [int(n) for n in re.findall(r"\d{1,3}", re.sub(r"[.,]0+\b", "", raw))][:2]
        rest = re.match(r"\d{1,3}", total)
        if len(found) == 1 and rest:
            found.append(int(rest[0]))
        if len(found) != 2:  # noqa: PLR2004 - número e total
            return ""
        number, count = found
    if not (MIN_INSTALLMENTS <= count <= MAX_INSTALLMENTS and 1 <= number <= count):
        return ""
    return f" PARCELA {number}/{count}"


def _described(row: dict[str, str], mapping: TableMapping) -> str:
    text = row.get(mapping.description, "").strip()
    suffix = _installment(row, mapping)
    if not suffix:
        return text[:MAX_DESCRIPTION].strip()
    known = read_installment(text)
    base = known.base if known else text
    return base[: MAX_DESCRIPTION - len(suffix)].strip() + suffix


def _cell(row: dict[str, str], column: str | None, limit: int) -> str:
    return row.get(column, "")[:limit].strip() if column else ""


def apply_mapping(
    table: Table, mapping: TableMapping
) -> tuple[list[OfxTransaction], list[ParseError]]:
    missing = [name for name in mapping.columns() if name not in table.headers]
    if missing or not (mapping.amount or (mapping.debit and mapping.credit)):
        raise TableFileError
    items: list[OfxTransaction] = []
    errors: list[ParseError] = []
    for number, values in enumerate(table.rows, start=2):  # linha 1 = cabeçalho
        row = dict(zip(table.headers, values, strict=False))
        try:
            amount = _amount(row, mapping)
            items.append(
                OfxTransaction(
                    fitid=(row.get(mapping.identifier, "") or None) if mapping.identifier else None,
                    posted=_date(row.get(mapping.date, ""), mapping.date_format),
                    amount=amount,
                    description=_described(row, mapping),
                    kind="",
                    category=_cell(row, mapping.category, MAX_NAME),
                    subcategory=_cell(row, mapping.subcategory, MAX_NAME),
                    title=_cell(row, mapping.title, MAX_TITLE),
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
