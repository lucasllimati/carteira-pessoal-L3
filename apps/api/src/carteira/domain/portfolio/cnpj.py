"""CNPJ da empresa ou do fundo, no cadastro do ativo (plano 2026-12-18-ficha-irpf-por-ativo).

Dado público (não é dado pessoal): vai para a ficha do IRPF (Bens e Direitos e a fonte
pagadora dos proventos). Guardado só com as 14 posições, sem pontuação.

- Desde julho de 2026 o CNPJ pode ter letras nas 12 primeiras posições (IN RFB 2.229/2024);
  os dois dígitos verificadores continuam números. O cálculo é o mesmo módulo 11, com cada
  posição valendo o código ASCII menos 48 (o "0" vale 0, o "A" vale 17).
- Tudo igual ("00000000000000") passa na conta e não existe: recusado.
"""

import re

from carteira.domain.portfolio.profile import InvalidProfileError

LENGTH = 14
_PUNCTUATION = re.compile(r"[\s./-]+")
_SHAPE = re.compile(r"[0-9A-Z]{12}[0-9]{2}")
_FIRST = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
_SECOND = (6, *_FIRST)
_MESSAGE = "CNPJ inválido: confira os 14 caracteres (o CPF não vale aqui)."


def _digit(body: str, weights: tuple[int, ...]) -> str:
    total = sum((ord(char) - 48) * weight for char, weight in zip(body, weights, strict=True))
    rest = total % 11
    return "0" if rest < 2 else str(11 - rest)  # noqa: PLR2004 - regra do módulo 11


def clean_cnpj(raw: str | None) -> str | None:
    """As 14 posições em maiúsculas, `None` se vazio; erro se não for um CNPJ válido."""
    if raw is None:
        return None
    text = _PUNCTUATION.sub("", raw).upper()
    if not text:
        return None
    if not _SHAPE.fullmatch(text) or len(set(text)) == 1:
        raise InvalidProfileError(_MESSAGE)
    first = _digit(text[:12], _FIRST)
    if text[12:] != first + _digit(text[:12] + first, _SECOND):
        raise InvalidProfileError(_MESSAGE)
    return text
