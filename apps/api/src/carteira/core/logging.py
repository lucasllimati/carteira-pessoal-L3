"""Logging com redação de PII (CPF, CNPJ, números longos de conta/cartão)."""

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TextIO, override

_PII_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), "***CPF***"),
    (re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"), "***CNPJ***"),
    (re.compile(r"\b\d{12,19}\b"), "***NUM***"),
)

# O uvicorn instala handlers próprios e não propaga para a raiz.
UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")
LOG_FILE_BYTES = 5 * 1024 * 1024
LOG_FILE_COPIES = 5
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def redact(text: str) -> str:
    """Substitui padrões de PII conhecidos por marcadores."""
    for pattern, replacement in _PII_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFormatter(logging.Formatter):
    """Formata o registro inteiro e só então redige.

    Cobre a mensagem, os argumentos, o traceback de exceções e o stack info,
    que um filtro sobre `record.msg` deixaria passar.
    """

    @override
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


class DropQueryFilter(logging.Filter):
    """Tira a consulta (`?...`) do endereço no log de acesso do uvicorn: filtros levam texto
    que a pessoa escreveu (o setor do cadastro) e os ativos dela."""

    @override
    def filter(self, record: logging.LogRecord) -> bool:
        # (cliente, método, caminho com a consulta, versão, status)
        if isinstance(record.args, tuple):
            record.args = tuple(
                arg.partition("?")[0] if isinstance(arg, str) else arg for arg in record.args
            )
        return True


def _file_handler(file: str) -> logging.Handler:
    """Arquivo com rotação: no máximo 30 MB no total, sem crescer para sempre."""
    path = Path(file)
    path.parent.mkdir(parents=True, exist_ok=True)
    return RotatingFileHandler(
        path, maxBytes=LOG_FILE_BYTES, backupCount=LOG_FILE_COPIES, encoding="utf-8", delay=True
    )


def configure_logging(level: str = "INFO", stream: TextIO | None = None, *, file: str = "") -> None:
    handlers: list[logging.Handler] = [
        logging.StreamHandler(stream if stream is not None else sys.stderr)
    ]
    if file:
        handlers.append(_file_handler(file))
    for handler in handlers:
        handler.setFormatter(RedactingFormatter(LOG_FORMAT))

    root = logging.getLogger()
    for old in root.handlers:
        if isinstance(old, RotatingFileHandler):
            old.close()
    root.handlers = list(handlers)
    root.setLevel(level)

    for name in UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = list(handlers)
        uvicorn_logger.propagate = False
    logging.getLogger("uvicorn.access").filters = [DropQueryFilter()]
    # O httpx escreve em INFO o endereço de cada consulta, com os ativos da pessoa.
    logging.getLogger("httpx").setLevel(logging.WARNING)
