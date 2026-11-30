"""Texto comparável das descrições de lançamento (regras de categoria)."""

import re
import unicodedata

_ALLOWED = re.compile(r"[^A-Z0-9 *.\-/&]")
_SPACES = re.compile(r"\s+")


def normalize(description: str) -> str:
    """Maiúsculo, sem acentos, sem caractere invisível e com espaços simples. Só letras,
    números, espaço e `* . - / &` ficam: o resto vira espaço."""
    decomposed = _SPACES.sub(" ", unicodedata.normalize("NFKD", description.upper()))
    plain = "".join(
        char
        for char in decomposed
        if not unicodedata.combining(char) and unicodedata.category(char) not in {"Cf", "Cc"}
    )
    return _SPACES.sub(" ", _ALLOWED.sub(" ", plain)).strip()
