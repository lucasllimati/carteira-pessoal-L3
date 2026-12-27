"""A tabela de palavras-chave que a pessoa cola da planilha dela: uma regra por linha.

As colunas são reconhecidas pelo cabeçalho ("Palavra-chave", "Categoria", "Subcategoria",
"Loja", "Etiqueta"). Sem cabeçalho, valem nesta ordem. Separadas por tabulação (o que o Excel
e o Google copiam), `;` ou `|`.
"""

import re
from dataclasses import dataclass

from carteira.domain.finance.text import normalize

type Column = str
_ORDER: tuple[Column, ...] = ("pattern", "category", "subcategory", "title", "tag")
# A ordem decide: "Subcategoria" também contém "categoria".
_HEADERS: tuple[tuple[Column, str], ...] = (
    ("subcategory", r"SUB ?-?CATEGORIA"),
    ("category", r"CATEGORIA"),
    ("pattern", r"PALAVRA|CHAVE|TEXTO|DESCRICAO|CONTEM|TERMO"),
    ("title", r"LOJA|NOME|PLATAFORMA|ESTABELECIMENTO"),
    ("tag", r"ETIQUETA|TAG|MARCADOR"),
)
_SEPARATORS = ("\t", ";", "|")


@dataclass(frozen=True, slots=True)
class TableLine:
    number: int  # a linha do texto colado, a partir de 1
    pattern: str
    category: str = ""
    subcategory: str = ""
    title: str = ""
    tag: str = ""


def _split(line: str, separator: str) -> list[str]:
    return [" ".join(cell.strip().strip('"').split()) for cell in line.split(separator)]


def _header(cells: list[str]) -> dict[int, Column] | None:
    """Coluna → o que ela é, se a primeira linha é um cabeçalho."""
    found: dict[int, Column] = {}
    for index, cell in enumerate(cells):
        name = normalize(cell)
        column = next((c for c, words in _HEADERS if re.search(words, name)), None)
        if column is not None and column not in found.values():
            found[index] = column
    return found if {"pattern", "category"} <= set(found.values()) else None


def parse_table(text: str) -> list[TableLine]:
    lines = [(n, line) for n, line in enumerate(text.splitlines(), start=1) if line.strip()]
    if not lines:
        return []
    separator = max(_SEPARATORS, key=lines[0][1].count)
    columns = _header(_split(lines[0][1], separator))
    if columns is not None:
        lines = lines[1:]
    else:
        columns = dict(enumerate(_ORDER))
    found = []
    for number, line in lines:
        cells = _split(line, separator)
        named = {columns[i]: cell for i, cell in enumerate(cells) if i in columns}
        if any(named.values()):
            found.append(TableLine(number, **({"pattern": ""} | named)))
    return found
