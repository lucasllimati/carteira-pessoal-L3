"""Nome do ativo para mostrar ao lado do código, a partir do nome público do provedor de
cotações ("Itaúsa S.A." → "Itaúsa"). Só exibição: nada é calculado nem decidido com ele."""

import re
import unicodedata

MAX_NAME = 60
MAX_RAW = 300
_SPACES = re.compile(r"\s+")
# O que vem depois é o tipo jurídico do fundo, igual para todos.
_FUND = re.compile(
    r"[\s-]*\b(?:fundos?\s+(?:de\s+)?(?:investimentos?|[ií]ndice)|classe\s+de\s+[ií]ndice"
    r"|fiagro|responsabilidade\s+limitada)\b.*",
    re.IGNORECASE,
)
_LEGAL = re.compile(
    r"[\s,]+(?:s\.?/?a\.?|inc\.?|corp\.?|corporation|ltda?\.?|plc|n\.v\.)$", re.IGNORECASE
)
_SHARE_CLASS = re.compile(r"(?:class|series|common|ordinary|unit|shares?)\b", re.IGNORECASE)
_SHORT_WORD = 4  # siglas ("CME", "WEG", "S&P") ficam como vieram


def display_name(raw: object) -> str | None:
    """Nome curto e limpo, ou `None` se não houver um nome utilizável."""
    if not isinstance(raw, str) or len(raw) > MAX_RAW:
        return None
    # Controle, invisível, substituto solto, uso privado e não atribuído.
    if any(unicodedata.category(char).startswith("C") for char in raw):
        return None
    text = _SPACES.sub(" ", raw).strip()
    text = _FUND.sub("", text) or text
    text = _LEGAL.sub("", _trade_name(text)).strip(" -,")
    if raw.isupper():
        text = " ".join(_readable(word) for word in text.split())
    if not any(char.isalnum() for char in text):
        return None
    return text if len(text) <= MAX_NAME else f"{text[: MAX_NAME - 1].rstrip()}…"


def _trade_name(text: str) -> str:
    """ "Petróleo Brasileiro S.A. - Petrobras" → "Petrobras": o lado curto é o conhecido."""
    left, dash, right = text.partition(" - ")
    if not dash or not right or _SHARE_CLASS.match(right):
        return text
    return min(left, right, key=len)


def _readable(word: str) -> str:
    if word == "ISHARES":
        return "iShares"
    return word.capitalize() if len(word) > _SHORT_WORD and word.isalpha() else word
