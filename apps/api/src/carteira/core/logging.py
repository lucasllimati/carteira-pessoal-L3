"""Logging estruturado com mascaramento de PII (CPF, CNPJ, números longos)."""

import logging
import re
from typing import override

_PII_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), "***CPF***"),
    (re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"), "***CNPJ***"),
    (re.compile(r"\b\d{12,19}\b"), "***NUM***"),
)


def redact(text: str) -> str:
    """Substitui padrões de PII conhecidos por marcadores."""
    for pattern, replacement in _PII_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class PiiRedactingFilter(logging.Filter):
    @override
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        return True


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.addFilter(PiiRedactingFilter())
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"),
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
