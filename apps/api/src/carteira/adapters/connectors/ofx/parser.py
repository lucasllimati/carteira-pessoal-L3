"""Extrato bancário OFX: v1 (SGML, tags de valor sem fechamento) e v2 (XML).

Sem parser XML (nada de entidade externa ou DTD a abrir): o arquivo é lido como uma
sequência de tags `<NOME>valor`, e as que interessam são separadas por bloco:
`<STMTTRN>` (lançamento), `<LEDGERBAL>` (saldo do banco) e o resto (conta e moeda).

- Texto: UTF-8 quando válido; senão Windows-1252 (o comum nos OFX dos bancos do Brasil).
- Valor: `TRNAMT` com ponto ou vírgula decimal, com os limites dos outros leitores.
- Data: os 8 primeiros dígitos de `DTPOSTED` (AAAAMMDD), entre 1970 e 2100.
- Descrição: `NAME` e `MEMO` juntos (sem repetir), sem caracteres invisíveis, até 200.
- Linha inválida vira `ParseError` (número = ordem do lançamento no arquivo) e não
  impede o resto; arquivo que não é OFX ou com lançamentos demais = `OfxFileError`.
- O número da conta (`ACCTID`) só sai daqui para reconhecer a conta (HMAC); nunca é
  logado nem gravado em claro.
"""

import html
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal

from carteira.adapters.connectors.base import ParseError, RowError, clean_cell_text, parse_decimal
from carteira.domain.errors import DomainError
from carteira.domain.ledger import require_business_date

MAX_TRANSACTIONS = 10_000
MAX_DESCRIPTION = 200
_MAX_FIELD = 255
_TAG = re.compile(r"<(/?)([A-Za-z0-9.]{1,32})>([^<]*)")
_CENT = Decimal("0.01")
_CURRENCY = re.compile(r"[A-Z]{3}")
# Um extrato por arquivo: de conta (STMTRS) ou de cartão de crédito (CCSTMTRS).
_STATEMENT = re.compile(r"<(CC)?STMTRS>", re.IGNORECASE)


class OfxFileError(ValueError):
    """Não é um OFX legível (ou passa dos limites): vira erro genérico de arquivo."""


@dataclass(frozen=True, slots=True)
class OfxTransaction:
    fitid: str | None
    posted: date
    amount: Decimal  # saída negativa
    description: str
    kind: str  # TRNTYPE (DEBIT, CREDIT, PAYMENT...), informativo
    # Só da planilha da própria pessoa (nomes como estão nela).
    category: str = ""
    subcategory: str = ""
    title: str = ""


@dataclass(slots=True)
class OfxStatement:
    kind: str = "bank"  # "bank" (STMTRS) ou "card" (CCSTMTRS)
    account_number: str | None = None
    currency: str | None = None
    balance: Decimal | None = None
    balance_date: date | None = None
    transactions: list[OfxTransaction] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


def _date(raw: str | None) -> date:
    text = (raw or "").strip()[:8]
    try:
        day = datetime.strptime(text, "%Y%m%d").date()  # noqa: DTZ007 - só a data
        require_business_date(day, "data")
    except (ValueError, DomainError):
        raise RowError("Data inválida no lançamento.") from None
    return day


def parse_money(raw: str | None) -> Decimal:
    """Valor em centavos. Vírgula e ponto juntos: o último é o decimal ("1,234.56" e
    "1.234,56"). Mais de 2 casas que não sejam zeros = erro (fração de centavo)."""
    text = (raw or "").strip()
    if not text:
        raise RowError("Lançamento sem valor.")
    comma, point = text.rfind(","), text.rfind(".")
    if comma >= 0 and point >= 0:
        text = text.replace(",", "") if point > comma else text.replace(".", "").replace(",", ".")
        value = parse_decimal(text, decimal_comma=False)
    else:
        value = parse_decimal(text, decimal_comma=comma >= 0)
    cents = value.quantize(_CENT, rounding=ROUND_HALF_EVEN)
    if cents != value:
        raise RowError("Valor com mais de 2 casas decimais.")
    return cents


def _amount(raw: str | None) -> Decimal:
    value = parse_money(raw)
    if value == 0:
        raise RowError("Lançamento com valor zero.")
    return value


def _text(raw: str | None, limit: int) -> str:
    return clean_cell_text(html.unescape(raw or "")[: limit * 4])[:limit].strip()


def _description(fields: dict[str, str]) -> str:
    name, memo = _text(fields.get("NAME"), _MAX_FIELD), _text(fields.get("MEMO"), _MAX_FIELD)
    if name and memo and memo not in name:
        joined = f"{name} - {memo}" if name not in memo else memo
    else:
        joined = name or memo
    return joined[:MAX_DESCRIPTION].strip()


def _transaction(fields: dict[str, str]) -> OfxTransaction:
    return OfxTransaction(
        fitid=_text(fields.get("FITID"), _MAX_FIELD) or None,
        posted=_date(fields.get("DTPOSTED")),
        amount=_amount(fields.get("TRNAMT")),
        description=_description(fields),
        kind=_text(fields.get("TRNTYPE"), 16).upper(),
    )


def parse_ofx(content: bytes) -> OfxStatement:
    text = _decode(content)
    if "<OFX>" not in text.upper():
        raise OfxFileError
    statements = [match.group(1) for match in _STATEMENT.finditer(text)]
    if len(statements) > 1:
        raise OfxFileError
    statement = OfxStatement(kind="card" if statements and statements[0] else "bank")
    top: dict[str, str] = {}
    ledger: dict[str, str] = {}
    current: dict[str, str] | None = None
    in_ledger = False
    count = 0
    for match in _TAG.finditer(text):
        closing, name, value = match.group(1), match.group(2).upper(), match.group(3).strip()
        if closing:
            if name == "STMTTRN" and current is not None:
                count += 1
                if count > MAX_TRANSACTIONS:
                    raise OfxFileError
                try:
                    statement.transactions.append(_transaction(current))
                except RowError as exc:
                    statement.errors.append(ParseError(count, str(exc)))
                current = None
            elif name == "LEDGERBAL":
                in_ledger = False
            continue
        if name == "STMTTRN":
            current = {}
        elif name == "LEDGERBAL":
            in_ledger = True
        elif value:
            target = current if current is not None else ledger if in_ledger else top
            target.setdefault(name, value)
    _header(statement, top, ledger)
    return statement


def _header(statement: OfxStatement, top: dict[str, str], ledger: dict[str, str]) -> None:
    """Conta, moeda e saldo do banco; saldo ilegível fica de fora (é só conferência)."""
    statement.account_number = _text(top.get("ACCTID"), 64) or None
    currency = _text(top.get("CURDEF"), 3).upper()
    statement.currency = currency if _CURRENCY.fullmatch(currency) else None
    try:
        statement.balance = parse_money(ledger.get("BALAMT")) if ledger.get("BALAMT") else None
        statement.balance_date = _date(ledger.get("DTASOF")) if ledger.get("DTASOF") else None
    except RowError:
        statement.balance = statement.balance_date = None
