"""Defesas comuns para ler planilhas .xlsx enviadas pela pessoa (Excel da B3).

- O zip é inspecionado antes de abrir: número de membros, tamanho descomprimido e
  taxa de compressão (contra zip bomb).
- O XML é lido com `defusedxml` (o openpyxl o usa sozinho quando instalado).
- Qualquer falha de leitura vira um erro genérico, sem repassar trechos do arquivo.
"""

import io
import zipfile
import zlib
from collections.abc import Iterator, Sequence
from typing import Protocol
from xml.etree.ElementTree import ParseError as XmlParseError

from defusedxml import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from carteira.adapters.connectors.base import normalize_label

MAX_COLUMNS = 40
# Linhas percorridas, inclusive as vazias: num arquivo esparso (linha 1 e depois a
# linha 10^12) o openpyxl gera uma tupla vazia para cada linha que falta.
MAX_SCANNED_ROWS = 60_000
# Nenhuma célula do Excel da B3 passa disto; texto maior é arquivo hostil.
MAX_CELL_CHARS = 256
MAX_SHARED_STRINGS_BYTES = 5 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
MAX_ZIP_MEMBERS = 200
INVALID_FILE = "Arquivo Excel inválido, corrompido ou grande demais."
READ_ERRORS = (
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


def is_safe_zip(content: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return False
    total = sum(member.file_size for member in members)
    compressed = sum(member.compress_size for member in members) or 1
    shared_strings = sum(
        member.file_size for member in members if member.filename.endswith("sharedStrings.xml")
    )
    return (
        len(members) <= MAX_ZIP_MEMBERS
        and total <= MAX_UNCOMPRESSED_BYTES
        and total / compressed <= MAX_COMPRESSION_RATIO
        and shared_strings <= MAX_SHARED_STRINGS_BYTES
    )


class HostileFileError(ValueError):
    """Planilha com conteúdo que nenhum relatório real tem (vira erro genérico de arquivo)."""


def reject_oversized(row: Sequence[object]) -> None:
    if has_oversized_cell(row):
        raise HostileFileError


def has_oversized_cell(row: Sequence[object]) -> bool:
    """Célula de texto maior que qualquer uma do Excel da B3 (len é O(1))."""
    return any(isinstance(cell, str) and len(cell) > MAX_CELL_CHARS for cell in row)


class _Sheet(Protocol):
    def iter_rows(
        self, *, max_row: int, max_col: int, values_only: bool
    ) -> Iterator[tuple[object, ...]]: ...


def scan_rows(sheet: _Sheet) -> Iterator[tuple[object, ...]]:
    """Linhas da aba, no máximo `MAX_SCANNED_ROWS` (lido na hora: os testes o reduzem)."""
    rows: Iterator[tuple[object, ...]] = sheet.iter_rows(
        max_row=MAX_SCANNED_ROWS, max_col=MAX_COLUMNS, values_only=True
    )
    return rows


def first_row_labels(content: bytes) -> list[str] | None:
    """Rótulos normalizados da primeira linha da primeira aba (para saber qual relatório
    da B3 é). `None` se o arquivo não for uma planilha segura e legível."""
    if not is_safe_zip(content):
        return None
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            rows = workbook.worksheets[0].iter_rows(
                max_row=1, max_col=MAX_COLUMNS, values_only=True
            )
            first = next(rows, ())
            if has_oversized_cell(first):
                return None
            return [normalize_label(str(cell or "")) for cell in first]
        finally:
            workbook.close()
    except READ_ERRORS:
        return None
