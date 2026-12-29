"""O lançamento escrito numa frase: "mercado 120 ontem no pix", "tênis 300 em 3x no cartão".

Só separa o que está escrito; a conta e a categoria vêm do que a pessoa já tem
(`application/finance/phrase.py`). Nada é gravado: a tela preenche o formulário, e ela confere.

- **Valor:** o que tem "R$" ou "reais"; senão o que tem centavos; senão o último número solto.
  "3x de 100" é a parcela: o total é 300.
- **Data:** hoje, ontem, anteontem, "dia 5", "05/12", "na sexta", "sexta-feira". Sem o mês ou o
  ano, vale a última vez que esse dia passou.
- **Forma:** Pix, boleto, débito, transferência ou dinheiro, com ou sem "no" antes.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.domain.finance.cards import MAX_INSTALLMENTS, MIN_INSTALLMENTS
from carteira.domain.finance.payment_way import PaymentWay

MAX_PHRASE = 120
_CENTURY = 100  # "26" é 2026
_MAX_AMOUNT = Decimal("1000000000")
_NUMBER = r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?"
_ALONE = rf"(?<![\w/.,-])(?P<n>{_NUMBER})(?P<mil>\s+mil\b)?(?![\w/]|[.,-]\d)"
_REAIS = (
    re.compile(rf"r\$\s*(?P<n>{_NUMBER})(?P<mil>\s+mil\b)?(?![\w/])", re.I),
    re.compile(rf"{_ALONE}\s*(?:reais|real|conto|contos)\b", re.I),
)
_BARE = re.compile(_ALONE, re.I)
_TIMES = re.compile(r"(?:\bem\s+)?(?<!\w)(\d{1,2})\s*(?:x|vezes|parcelas)(?!\w)(\s+de\b)?", re.I)
_DAY_MONTH = re.compile(
    r"(?:\b(?:no dia|dia|em)\s+)?(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?(?![\d/])", re.I
)
_DAY = re.compile(r"\b(?:no\s+)?dia\s+(\d{1,2})(?![\w/,.])", re.I)
_NEAR = re.compile(r"\b(hoje|anteontem|ontem)\b", re.I)
_WEEK = ("segunda", "ter[cç]a", "quarta", "quinta", "sexta", "s[aá]bado", "domingo")
_WEEKDAY = re.compile(
    rf"\bn[ao]\s+(?P<a>{'|'.join(_WEEK)})(?:-feira)?(?:\s+passad[ao])?\b"
    rf"|\b(?P<b>{'|'.join(_WEEK[:5])})-feira(?:\s+passada)?\b",
    re.I,
)
_LINK = r"(?:\b(?:no|na|em|de|por|com|via|pelo)\s+)?"
_WAYS = (
    (PaymentWay.PIX, re.compile(rf"{_LINK}\bpix\b", re.I)),
    (PaymentWay.BOLETO, re.compile(rf"{_LINK}\bboleto\b", re.I)),
    (PaymentWay.DEBIT, re.compile(rf"{_LINK}(?:\bcart[aã]o de )?\bd[eé]bito\b", re.I)),
    (PaymentWay.TRANSFER, re.compile(rf"{_LINK}\b(?:transfer[eê]ncia|ted)\b", re.I)),
    (PaymentWay.CASH, re.compile(r"\bem (?:dinheiro|esp[eé]cie)\b", re.I)),
)
_CARD = re.compile(rf"{_LINK}\b(?:cart[aã]o(?: de cr[eé]dito)?|cr[eé]dito)\b", re.I)
_IN = re.compile(r"^\s*(?:eu\s+)?(?:recebi|ganhei|entrou|entraram|caiu|vendi)\b|^\s*\+", re.I)
_OUT = re.compile(r"^\s*(?:eu\s+)?(?:gastei|paguei|comprei|saiu|foram|foi|dei)\b", re.I)
_EDGE = r"(?:no|na|em|de|do|da|com|para|pra|pro|por|e|o|a|um|uma)"


@dataclass(frozen=True, slots=True)
class Phrase:
    name: str  # o que sobrou, com a conta ainda dentro
    amount: Decimal | None  # o total da compra, sem sinal
    incoming: bool
    day: date
    installments: int | None
    way: PaymentWay | None
    card: bool  # disse cartão, crédito ou parcelas


def _value(found: re.Match[str]) -> Decimal | None:
    text = found["n"]
    if "," in text or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", text):
        text = text.replace(".", "").replace(",", ".")
    value = Decimal(text) * (1000 if found["mil"] else 1)
    return value if 0 < value < _MAX_AMOUNT else None


def _last(day: int, month: int | None, year: int | None, today: date) -> date | None:
    """A data escrita; sem mês ou ano, a última que já passou (ou hoje)."""
    if year is not None and month is not None:
        try:
            return date(year if year >= _CENTURY else 2000 + year, month, day)
        except ValueError:
            return None
    # 29/2 pode estar a até oito anos; um dia do mês, a até dois meses.
    for back in range(97):
        at = today.year * 12 + today.month - 1 - back
        if month is not None and at % 12 + 1 != month:
            continue
        try:
            found = date(at // 12, at % 12 + 1, day)
        except ValueError:
            continue
        if found <= today:
            return found
    return None


def _cut(text: str, found: re.Match[str]) -> str:
    return f"{text[: found.start()]} {text[found.end() :]}"


def _read_day(text: str, today: date) -> tuple[date, str]:
    if found := _NEAR.search(text):
        back = {"hoje": 0, "ontem": 1, "anteontem": 2}[found[1].lower()]
        return today - timedelta(days=back), _cut(text, found)
    if found := _DAY_MONTH.search(text):
        day = _last(int(found[1]), int(found[2]), int(found[3]) if found[3] else None, today)
        return (day, _cut(text, found)) if day else (today, text)
    if found := _DAY.search(text):
        day = _last(int(found[1]), None, None, today)
        return (day, _cut(text, found)) if day else (today, text)
    if found := _WEEKDAY.search(text):
        said = found["a"] or found["b"]
        index = next(i for i, name in enumerate(_WEEK) if re.fullmatch(name, said, re.I))
        return today - timedelta(days=(today.weekday() - index) % 7), _cut(text, found)
    return today, text


def _read_amount(text: str) -> tuple[Decimal | None, str]:
    for pattern in _REAIS:
        if found := pattern.search(text):
            return _value(found), _cut(text, found)
    alone = list(_BARE.finditer(text))
    if not alone:
        return None, text
    cents = [found for found in alone if re.search(r"[.,]\d{1,2}$", found["n"]) or found["mil"]]
    found = (cents or alone)[-1]
    return _value(found), _cut(text, found)


def tidy(text: str) -> str:
    """Sem ligações soltas nas pontas ("no", "de") e com a primeira letra maiúscula."""
    text = re.sub(r"\s+", " ", text).strip(" ,.;:-+")
    before = None
    while before != text:
        before = text
        text = re.sub(rf"^{_EDGE}\s+|\s+{_EDGE}$|^{_EDGE}$", "", text, flags=re.I).strip(" ,.;:-+")
    return text[:1].upper() + text[1:]


def read_phrase(text: str, today: date) -> Phrase:
    incoming = _IN.search(text) is not None
    text = _OUT.sub(" ", _IN.sub(" ", text))
    times, each = None, False
    found = _TIMES.search(text)
    if found and MIN_INSTALLMENTS <= int(found[1]) <= MAX_INSTALLMENTS and not incoming:
        times, each, text = int(found[1]), found[2] is not None, _cut(text, found)
    day, text = _read_day(text, today)
    way = None
    for kind, words in _WAYS:
        if found := words.search(text):
            way, text = kind, _cut(text, found)
            break
    card = way is None and _CARD.search(text) is not None
    if card:
        text = _CARD.sub(" ", text, count=1)
    amount, text = _read_amount(text)
    if amount is not None and times and each:
        amount *= times
    return Phrase(tidy(text), amount, incoming, day, times, way, card or times is not None)
