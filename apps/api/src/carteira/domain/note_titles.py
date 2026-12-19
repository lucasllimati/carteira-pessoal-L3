"""O código do ativo pelo nome que a nota de corretagem traz.

A nota de ações não traz o código, só a "Especificação do título" ("TAURUS ARMAS PN N2"):
o nome abreviado da empresa, a classe (ON, PN, PNA, UNT...) e o segmento de listagem.
A sugestão compara as palavras do nome com o nome das empresas que a pessoa já tem
(cadastro) e monta o código com a raiz de 4 letras e o dígito da classe. Na dúvida (duas
empresas servem, ou nenhuma), não sugere: a pessoa digita.
"""

import re
import unicodedata
from collections.abc import Mapping

MAX_TITLE = 120
# Dígito do código por classe (padrão da B3).
_CLASS_DIGIT = {
    "ON": "3",
    "PN": "4",
    "PNA": "5",
    "PNB": "6",
    "PNC": "7",
    "PND": "8",
    "UNT": "11",
    "UNIT": "11",
}
# Segmento de listagem e marcas de provento/evento: não fazem parte do nome.
_NOISE = frozenset(
    {"N1", "N2", "NM", "MA", "MB", "M2", "ED", "EJ", "EDJ", "EX", "ER", "EB", "ES", "ATZ", "CI"}
)
_ROOT = re.compile(r"^([A-Z0-9]{4})(\d{1,2})$")


def title_key(title: str) -> str:
    """O nome como chave: maiúsculas, sem acento e com um espaço entre as palavras."""
    plain = unicodedata.normalize("NFKD", title)
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return " ".join(plain.upper().split())[:MAX_TITLE]


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Z0-9]+", title_key(text))


def _fits(words: list[str], name: list[str]) -> bool:
    """Cada palavra do título abre alguma palavra do nome da empresa."""
    return all(any(other.startswith(word) for other in name) for word in words)


class Suggester:
    """Sugere códigos para muitos títulos: as palavras dos nomes são montadas uma vez, e
    cada título (eles se repetem muito entre notas) é resolvido uma vez só."""

    def __init__(self, names: Mapping[str, str]) -> None:
        self._names = [(code, _words(name)) for code, name in sorted(names.items()) if name]
        self._seen: dict[str, str | None] = {}

    def __call__(self, title: str) -> str | None:
        key = title_key(title)
        if key not in self._seen:
            self._seen[key] = self._suggest(key)
        return self._seen[key]

    def _suggest(self, title: str) -> str | None:
        words = _words(title)
        digit = next((_CLASS_DIGIT[w] for w in reversed(words) if w in _CLASS_DIGIT), None)
        words = [w for w in words if w not in _CLASS_DIGIT and w not in _NOISE]
        if not words:
            return None
        codes = [code for code, name in self._names if _fits(words, name)]
        roots = {found[1] for code in codes if (found := _ROOT.match(code))}
        if digit is None:
            return codes[0] if len(codes) == 1 else None
        if len(roots) != 1:
            return None
        return f"{roots.pop()}{digit}"


def suggest_ticker(title: str, names: Mapping[str, str]) -> str | None:
    """O código provável do título, dados os códigos conhecidos e o nome de cada empresa."""
    return Suggester(names)(title)
