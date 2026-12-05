"""Nota de corretagem no padrão SINACOR (Rico e XP), a partir do **texto** do PDF com o
desenho da página (uma página por `\\f`).

Cada folha com "Líquido para" fecha uma nota; folha sem ele continua na seguinte, que
precisa ter o mesmo número. Só mercado à vista e fracionário. A nota só é aceita quando
quantidade vezes preço bate em cada linha, as linhas somam o "Valor líquido das operações" e
as taxas listadas levam dele ao "Líquido para" (com ou sem o IRRF). Mensagens nunca
repetem trechos do arquivo.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from carteira.adapters.connectors.base import ParseError
from carteira.domain.brokerage import BrokerageNote, NoteTrade, withholding_within_law
from carteira.domain.ledger import TradeSide

MAX_CHARS = 2_000_000
MAX_PAGES = 200
MAX_TRADES = 2000
_MAX_SETTLEMENT = timedelta(days=10)  # D+2, com folga para feriados
_CENT = Decimal("0.01")
_ZERO = Decimal(0)
_MONEY = r"(\d{1,3}(?:\.\d{3}){0,4},\d{2})"
_HEADER = re.compile(r"^\s*(\d{1,15})\s+\d{1,4}\s+(\d{2}/\d{2}/\d{4})\s*$")
_TRADE = re.compile(
    r"-BOVESPA\s+(?P<side>[CV])\s+(?P<market>VISTA|FRACIONARIO)\s+(?P<spec>\S.{0,120}?)\s+"
    r"(?P<quantity>\d{1,3}(?:\.\d{3}){0,3}|\d{1,12})\s+"
    r"(?P<price>\d{1,3}(?:\.\d{3}){0,3},\d{2,8})\s+" + _MONEY + r"\s+[DC]\s*$"
)
_TICKER = re.compile(r"\b([A-Z]{4}\d{1,2})F?\b")
_OBSERVATION = re.compile(r"[#@\d]+|D")
# Despesas destacadas na nota: todas entram no custo (Perguntão 2026, pergunta 708:
# "corretagens, emolumentos etc."). Crédito (`C`) abate o que foi pago. O IRRF não é despesa.
_COSTS = (
    "Taxa de liquidação",
    "Taxa de Registro",
    "Taxa de termo/opções",
    "Taxa A.N.A.",
    "Emolumentos",
    "Taxa de Transf. de Ativos",
    "Taxa Operacional",
    "Execução",
    "Taxa de Custódia",
    "Impostos",
    "Outros",
)
_OPERATIONS = re.compile(r"Valor líquido das operações\s+" + _MONEY + r"(?:\s+([DC])\b)?")
_SETTLEMENT = re.compile(r"Líquido para\s+(\d{2}/\d{2}/\d{4})\s+" + _MONEY + r"(?:\s+([DC])\b)?")
_WITHHELD = re.compile(r"I\.R\.R\.F\. s/ operações, base \S{0,3}?[\d.]{1,20},\d{2}\s+" + _MONEY)


class _NoteError(ValueError):
    """Motivo, em pt-BR, para recusar uma folha."""


@dataclass(slots=True)
class NotesResult:
    notes: list[BrokerageNote] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)  # `line` = folha


def _number(text: str) -> Decimal:
    return Decimal(text.replace(".", "").replace(",", "."))


def _date(text: str) -> date:
    try:
        return datetime.strptime(text, "%d/%m/%Y").date()  # noqa: DTZ007 - só a data
    except ValueError:
        raise _NoteError("data inválida.") from None


def _header(lines: list[str]) -> tuple[str, date]:
    for index, line in enumerate(lines):
        if "Nr. nota" in line and "Data pregão" in line:
            for following in lines[index + 1 : index + 4]:
                if found := _HEADER.match(following):
                    return found[1], _date(found[2])
    raise _NoteError("folha não reconhecida como nota de corretagem.")


def _trade(line: str) -> NoteTrade:
    # Espaços repetidos fariam a expressão retroceder sem fim numa linha forjada.
    found = _TRADE.search(" ".join(line.split()))
    if found is None:
        raise _NoteError("há um negócio em mercado ou formato ainda não suportado.")
    words = found["spec"].split()
    while words and _OBSERVATION.fullmatch(words[-1]):
        words.pop()
    title = " ".join(words)
    ticker = _TICKER.search(title)
    quantity, price = _number(found["quantity"]), _number(found["price"])
    value = _number(found[6])
    if quantity <= 0 or abs(quantity * price - value) > _CENT:
        raise _NoteError("um negócio não bate: quantidade vezes preço difere do valor.")
    side = TradeSide.BUY if found["side"] == "C" else TradeSide.SELL
    return NoteTrade(side, ticker[1] if ticker else None, title, quantity, price, value)


def _signed(value: str, letter: str | None) -> Decimal:
    return -_number(value) if letter == "C" else _number(value)


def _costs(text: str) -> Decimal:
    total = _ZERO.quantize(_CENT)
    for label in _COSTS:
        found = re.search(re.escape(label) + r"\s+" + _MONEY + r"(?:[ \t]+([DC])\b)?", text)
        if found:
            total += _signed(found[1], found[2])
    return total


def _close(number: str, day: date, trades: list[NoteTrade], text: str) -> BrokerageNote:
    operations, settlement = _OPERATIONS.search(text), _SETTLEMENT.search(text)
    if operations is None or settlement is None or not trades:
        raise _NoteError("nota incompleta: faltam negócios ou o resumo financeiro.")
    traded = sum((t.value if t.side is TradeSide.BUY else -t.value for t in trades), _ZERO)
    stated = _signed(operations[1], operations[2])
    paid = _signed(settlement[2], settlement[3])
    costs = _costs(text)
    found = _WITHHELD.search(text)
    if found is None and "I.R.R.F." in text:
        raise _NoteError("não deu para ler o IRRF informado.")
    withheld = _number(found[1]) if found else _ZERO.quantize(_CENT)
    gaps = (paid - stated - costs, paid - stated - costs - withheld)
    if abs(traded - stated) > _CENT or all(abs(gap) > _CENT for gap in gaps) or costs < 0:
        raise _NoteError("os totais da nota não fecham com os negócios e as taxas lidas.")
    settles = _date(settlement[1])
    # A data do pregão pode substituir a do lançamento: tem de combinar com a liquidação.
    if not timedelta(0) <= settles - day <= _MAX_SETTLEMENT:
        raise _NoteError("as datas de pregão e liquidação não combinam.")
    # Só se compensa o que foi retido: o valor impresso conta quando saiu do líquido e
    # cabe no que a lei manda reter (um número lido errado não zera o DARF).
    retained = (
        found is not None
        and (withheld == 0 or abs(gaps[1]) < abs(gaps[0]))
        and withholding_within_law(withheld, trades, day)
    )
    return BrokerageNote(number, day, settles, tuple(trades), costs, withheld, retained)


def _sheet(
    page: str, carried: tuple[str, list[NoteTrade]] | None
) -> tuple[str, date, list[NoteTrade]]:
    """Número, data e negócios da folha, somados aos da folha anterior sem resumo."""
    lines = page.splitlines()
    number, day = _header(lines)
    trades = [_trade(line) for line in lines if "-BOVESPA " in line]
    if carried is None:
        return number, day, trades
    if carried[0] != number:
        raise _NoteError("a folha anterior ficou sem o resumo financeiro.")
    return number, day, carried[1] + trades


def parse_notes(text: str) -> NotesResult:
    result = NotesResult()
    pages = [p for p in text.split("\f") if p.strip()]
    if not pages or len(text) > MAX_CHARS or len(pages) > MAX_PAGES:
        result.errors.append(ParseError(0, "Arquivo vazio ou grande demais para uma nota."))
        return result
    carried: tuple[str, list[NoteTrade]] | None = None
    count = 0
    for sheet, page in enumerate(pages, start=1):
        try:
            number, day, trades = _sheet(page, carried)
            carried = None
            if _SETTLEMENT.search(page) is None and sheet < len(pages):
                carried = (number, trades)
                continue
            count += len(trades)
            if count > MAX_TRADES:
                result.errors.append(ParseError(sheet, "Negócios demais num arquivo só."))
                break
            result.notes.append(_close(number, day, trades, page))
        except _NoteError as error:
            carried = None
            result.errors.append(ParseError(sheet, f"Folha {sheet}: {error}"))
    return result
