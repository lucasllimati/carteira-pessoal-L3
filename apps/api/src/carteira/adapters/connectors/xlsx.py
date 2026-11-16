"""Defesas comuns para ler planilhas .xlsx enviadas pela pessoa (Excel da B3).

- O zip é inspecionado antes de abrir: número de membros, tamanho descomprimido e
  taxa de compressão (contra zip bomb).
- O XML é lido com `defusedxml` (o openpyxl o usa sozinho quando instalado).
- Qualquer falha de leitura vira um erro genérico, sem repassar trechos do arquivo.
"""

import io
import zipfile
import zlib
from xml.etree.ElementTree import ParseError as XmlParseError

from defusedxml import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from carteira.adapters.connectors.base import normalize_label

MAX_COLUMNS = 40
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
    return (
        len(members) <= MAX_ZIP_MEMBERS
        and total <= MAX_UNCOMPRESSED_BYTES
        and total / compressed <= MAX_COMPRESSION_RATIO
    )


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
            return [normalize_label(str(cell or "")) for cell in next(rows, ())]
        finally:
            workbook.close()
    except READ_ERRORS:
        return None
