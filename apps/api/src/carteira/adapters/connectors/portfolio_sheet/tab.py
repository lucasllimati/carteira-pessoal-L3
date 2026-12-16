"""Uma aba da planilha da carteira: cabeçalho, linhas com `id` e erros por linha."""

import re
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from carteira.adapters.connectors.base import (
    ParseError,
    RowError,
    normalize_label,
    parse_decimal,
)
from carteira.adapters.connectors.xlsx import MAX_COLUMNS, MAX_SCANNED_ROWS, reject_oversized
from carteira.domain.errors import DomainError
from carteira.domain.money import Currency

ID_COLUMN = "id"
_AMBIGUOUS = re.compile(r"[1-9]\d{0,2}\.\d{3}")
MAX_LINE_ERRORS = 200


@dataclass(frozen=True, slots=True)
class SheetRow[T]:
    line: int
    value: T
    row_id: uuid.UUID | None
    written: T | None = None  # com o código digitado, quando `value` já tem o de hoje


@dataclass(slots=True)
class SheetTab[T]:
    rows: list[SheetRow[T]] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)  # as primeiras
    error_total: int = 0
    has_ids: bool = False

    def add_error(self, line: int, message: str) -> None:
        self.error_total += 1
        if len(self.errors) < MAX_LINE_ERRORS:
            self.errors.append(ParseError(line, message))


@dataclass(frozen=True, slots=True)
class Cells:
    """As células de uma linha pelo nome da coluna."""

    row: Sequence[object]
    index: dict[str, int]
    decimal_comma: bool | None  # `None`: Excel, onde o próprio texto diz

    def get(self, name: str, default: str = "") -> object:
        position = self.index.get(name)
        value = self.row[position] if position is not None and position < len(self.row) else None
        if isinstance(value, str):
            value = value.strip()
        return default if value is None or value == "" else value

    def decimal(self, name: str, default: str = "") -> Decimal:
        raw = self.get(name, default)
        if self.decimal_comma is None and isinstance(raw, str) and _AMBIGUOUS.fullmatch(raw):
            # Texto no Excel: "1.500" é mil e quinhentos ou um e meio? Não adivinha.
            raise RowError(f"Em {name}, escreva {raw} sem o ponto de milhar ou com vírgula.")
        # Texto dentro do Excel: a vírgula diz se o formato é o brasileiro.
        comma = "," in str(raw) if self.decimal_comma is None else self.decimal_comma
        return parse_decimal(raw, decimal_comma=comma)

    def optional_decimal(self, name: str) -> Decimal | None:
        return None if self.get(name) == "" else self.decimal(name)

    def currency(self) -> Currency:
        try:
            return Currency(str(self.get("moeda", "BRL")).upper())
        except ValueError:
            raise RowError("Moeda deve ser BRL ou USD.") from None

    def row_id(self) -> uuid.UUID | None:
        raw = str(self.get(ID_COLUMN))
        try:
            return uuid.UUID(raw) if raw else None
        except ValueError:
            raise RowError("A coluna id foi alterada. Deixe vazia para criar um novo.") from None


def labels_of(row: Sequence[object]) -> list[str]:
    return [normalize_label(str(cell or "")) for cell in row[:MAX_COLUMNS]]


def read_tab[T](
    rows: Iterable[Sequence[object]],
    required: Sequence[str],
    to_value: Callable[[Cells], T],
    *,
    decimal_comma: bool | None,
) -> SheetTab[T]:
    """Uma linha inválida vira erro e as outras seguem."""
    result = SheetTab[T]()
    index: dict[str, int] | None = None
    line = 0
    for line, row in enumerate(rows, start=1):
        reject_oversized(row)
        if index is None:
            labels = labels_of(row)
            missing = [name for name in required if name not in labels]
            if missing:
                result.add_error(1, f"Colunas obrigatórias ausentes: {', '.join(missing)}.")
                return result
            index = {name: position for position, name in enumerate(labels)}
            result.has_ids = ID_COLUMN in index
            continue
        if not any(str(cell or "").strip() for cell in row):
            continue
        cells = Cells(row, index, decimal_comma)
        try:
            result.rows.append(SheetRow(line, to_value(cells), cells.row_id()))
        except (RowError, DomainError) as exc:
            result.add_error(line, str(exc))
    if line >= MAX_SCANNED_ROWS:
        # O leitor do Excel para aqui: o resto não foi lido, então nada pode ser excluído.
        result.add_error(0, "Planilha com linhas demais: as últimas não foram lidas.")
    if index is None:
        result.add_error(1, "Arquivo vazio ou sem cabeçalho.")
    return result
