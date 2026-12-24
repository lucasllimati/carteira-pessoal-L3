"""Nome da corretora ou do banco de uma negociação (só para a pessoa se achar).

O mesmo lugar vem escrito de vários jeitos: "XP INVESTIMENTOS CCTVM S/A" no arquivo da B3 e
"xp" digitado. Os conhecidos ganham um nome curto só, para a lista e o filtro não os
separarem. Não entra em conta nenhuma, nem em posição, preço médio ou imposto.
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


_BY_WORDS = tuple((_words(key), name) for key, name in _KNOWN)


def broker_in_file(label: str) -> str | None:
    """O nome por extenso do arquivo: curto se for conhecido; senão, como veio."""
    words = _words(label)
    for key, name in _BY_WORDS:
        size = len(key)
        if any(words[start : start + size] == key for start in range(len(words) - size + 1)):
            return name
    return label or None


def typed_broker(text: str) -> str:
    """O que a pessoa digitou. Só troca quando é exatamente um nome conhecido ("xp" → "XP"):
    "XP conjunta" fica como ela escreveu."""
    words = _words(text)
    return next((name for key, name in _BY_WORDS if words in {key, _words(name)}), text)
