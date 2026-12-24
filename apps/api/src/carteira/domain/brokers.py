"""Nome da corretora ou do banco de uma negociação (só para a pessoa se achar).

O mesmo lugar vem escrito de vários jeitos: "XP INVESTIMENTOS CCTVM S/A" no arquivo da B3 e
"xp" digitado. Os conhecidos ganham um nome curto só, para a lista e o filtro não os
separarem. Não entra em conta nenhuma, nem em posição, preço médio ou imposto.

O número da conta é dado bancário (P1) e não fica em claro: `has_account_number` vale igual
para o que a pessoa digita e para o que vem do arquivo.
"""

import re
import unicodedata

# Palavras que identificam (sem acento) → nome mostrado. A ordem importa: a Rico e a Clear
# trazem "Grupo XP" no nome, e a Toro, "Santander".
_KNOWN = (
    ("rico", "Rico"),
    ("clear", "Clear"),
    ("xp", "XP"),
    ("btg", "BTG Pactual"),
    ("nomad", "Nomad"),
    ("avenue", "Avenue"),
    ("nu invest", "NuInvest"),
    ("nuinvest", "NuInvest"),
    ("easynvest", "NuInvest"),
    ("nubank", "Nubank"),
    ("inter", "Inter"),
    ("itau", "Itaú"),
    ("agora", "Ágora"),
    ("bradesco", "Bradesco"),
    ("toro", "Toro"),
    ("santander", "Santander"),
    ("genial", "Genial"),
    ("c6", "C6 Bank"),
    ("safra", "Safra"),
    ("banco do brasil", "Banco do Brasil"),
    ("caixa economica", "Caixa"),
    ("warren", "Warren"),
    ("orama", "Órama"),
    ("interactive brokers", "Interactive Brokers"),
    ("schwab", "Charles Schwab"),
)


def _words(text: str) -> tuple[str, ...]:
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return tuple(re.findall(r"[a-z0-9]+", plain.casefold()))


# Prontos uma vez só: um arquivo tem até 50 mil linhas.
_EXACT: dict[tuple[str, ...], str] = {}
_BY_FIRST_WORD: dict[str, list[tuple[int, tuple[str, ...], str]]] = {}
for _rank, (_key, _name) in enumerate(_KNOWN):
    _EXACT.setdefault(_words(_key), _name)
    _EXACT.setdefault(_words(_name), _name)
    _BY_FIRST_WORD.setdefault(_words(_key)[0], []).append((_rank, _words(_key), _name))

_MAX_DIGITS = 3  # "C6 Bank", "XP conta 2"; mais que isso parece agência, conta ou CPF


def has_account_number(text: str) -> bool:
    """Mais de 3 algarismos no texto todo, juntos ou não: não é nome de corretora."""
    return sum(char.isdigit() for char in text) > _MAX_DIGITS


def broker_in_file(label: str) -> str | None:
    """O nome por extenso do arquivo: curto se for conhecido; senão, como veio."""
    words = _words(label)
    found = [
        (rank, name)
        for start, word in enumerate(words)
        for rank, key, name in _BY_FIRST_WORD.get(word, ())
        if words[start : start + len(key)] == key
    ]
    return min(found)[1] if found else label or None


def typed_broker(text: str) -> str:
    """O que a pessoa digitou. Só troca quando é exatamente um nome conhecido ("xp" → "XP"):
    "XP conjunta" fica como ela escreveu."""
    return _EXACT.get(_words(text), text)
