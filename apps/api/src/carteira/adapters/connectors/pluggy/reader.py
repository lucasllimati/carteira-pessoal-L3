"""O que a Pluggy devolve, lido como extrato: o mesmo formato do OFX, para a importação ser uma só.

- **Sinal:** na conta, saída é negativa. No cartão a Pluggy usa o contrário (compra positiva).
- **Data:** instante em UTC → dia em São Paulo. Meia-noite UTC em ponto é data sem hora.
- **Pendente:** na conta fica de fora (agendado ou bloqueado, ainda não mexeu no saldo). No
  cartão a compra da fatura aberta vem como pendente e entra (o id não muda quando ela é
  confirmada); a parcela que ainda vai cair, não.
- **Parcela:** "3/10" vai para o texto quando o banco informa e a descrição não traz.
- **Outra moeda:** vale o valor na moeda da conta; sem ele, a linha fica de fora e é contada.
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation
from uuid import UUID
from zoneinfo import ZoneInfo

from carteira.adapters.connectors.ofx.parser import OfxStatement, OfxTransaction
from carteira.adapters.connectors.pluggy.client import Json
from carteira.domain.brokers import broker_in_file
from carteira.domain.finance.accounts import AccountKind, Institution
from carteira.domain.finance.cards import MAX_INSTALLMENTS, read_installment
from carteira.domain.finance.text import normalize

_SAO_PAULO = ZoneInfo("America/Sao_Paulo")
_MAX_TEXT = 180
_MAX_NAME = 60
_LIMIT = Decimal("1e15")
_B3_CODE = re.compile(r"[A-Z][A-Z0-9]{3}[0-9]{1,2}F?")
_CNPJ = re.compile(r"[0-9A-Z]{12}[0-9]{2}")
_CENT = Decimal("0.01")
_CURRENCIES = {"BRL", "USD"}
# O conector pessoal da Pluggy não é um banco: o nome vem da conta.
_NOT_A_BANK = {"meupluggy", "meu pluggy", "pluggy passport"}
_INSTITUTIONS = {
    "nubank": Institution.NUBANK,
    "nu pagamentos": Institution.NUBANK,
    "inter": Institution.INTER,
    "bradesco": Institution.BRADESCO,
    "itau": Institution.ITAU,
    "mercado pago": Institution.MERCADO_PAGO,
    "rico": Institution.RICO,
    "xp": Institution.XP,
    "american express": Institution.AMEX,
    "amex": Institution.AMEX,
    "porto": Institution.PORTO_SEGURO,
    "caixa": Institution.CAIXA,
}


@dataclass(frozen=True, slots=True)
class BankAccount:
    """Uma conta ou cartão que a conexão oferece."""

    external_id: UUID
    kind: AccountKind
    bank: str
    institution: Institution
    currency: str
    balance: Decimal | None  # só de conta: no cartão a dívida tem regra própria
    closing_day: int | None
    due_day: int | None


def _text(raw: object, limit: int) -> str:
    if not isinstance(raw, str):
        return ""
    return " ".join("".join(c if c.isprintable() else " " for c in raw).split())[:limit].strip()


def _money(raw: object) -> Decimal | None:
    if isinstance(raw, bool) or not isinstance(raw, (int, Decimal)):
        return None
    try:
        value = Decimal(raw)
        return value.quantize(_CENT) if value.is_finite() and abs(value) < _LIMIT else None
    except InvalidOperation:
        return None


def _day(raw: object) -> date | None:
    if not isinstance(raw, str):
        return None
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if moment.tzinfo is None or moment.astimezone(UTC).time() == time(0):
        return moment.date()
    return moment.astimezone(_SAO_PAULO).date()


def institution_of(*names: str) -> Institution:
    words = f" {normalize(' '.join(names))} ".casefold()
    for name, found in _INSTITUTIONS.items():
        if f" {name} " in words or (len(name) > len("inter") and name in words):
            return found
    return Institution.OTHER


def needs_renewal(item: Json) -> bool:
    """A autorização venceu ou o banco pediu para entrar de novo."""
    return item.get("status") in {"LOGIN_ERROR", "WAITING_USER_INPUT"} or (
        item.get("executionStatus") in {"USER_AUTHORIZATION_EXPIRED", "USER_AUTHORIZATION_REVOKED"}
    )


def consent_ends(item: Json) -> date | None:
    """O dia em que a autorização acaba, se o banco pôs prazo."""
    raw = item.get("consentExpiresAt")
    try:
        moment = datetime.fromisoformat(raw) if isinstance(raw, str) else None
    except ValueError:
        return None
    if moment is None or moment.tzinfo is None:
        return None
    return moment.astimezone(_SAO_PAULO).date()


@dataclass(frozen=True, slots=True)
class BankInvestment:
    """Um investimento que o banco mostra. `code`: código da bolsa ou CNPJ do fundo."""

    name: str
    code: str | None
    quantity: Decimal | None
    balance: Decimal | None
    currency: str


def read_investments(rows: list[Json]) -> list[BankInvestment]:
    """Os que ainda têm saldo. O código fracionário (PETR4F) é o mesmo papel."""
    found = []
    for row in rows:
        if row.get("status") == "TOTAL_WITHDRAWAL":
            continue
        quantity, balance = _quantity(row.get("quantity")), _money(row.get("balance"))
        if not quantity and not balance:
            continue
        code = _text(row.get("code"), _MAX_NAME).upper()
        cnpj = re.sub(r"[./-]", "", code)
        if _B3_CODE.fullmatch(code):
            code = code.removesuffix("F")
        else:
            code = cnpj if _CNPJ.fullmatch(cnpj) else ""
        currency = row.get("currencyCode")
        found.append(
            BankInvestment(
                _text(row.get("name"), _MAX_NAME) or code or "Investimento",
                code or None,
                quantity,
                balance,
                currency if isinstance(currency, str) and currency in _CURRENCIES else "BRL",
            )
        )
    return found


@dataclass(frozen=True, slots=True)
class BankBoxes:
    """As caixinhas de um banco com a mesma taxa. `cdi_pct` nulo: o banco não disse, ou não é o
    CDI."""

    bank: str
    cdi_pct: Decimal | None
    gross: Decimal
    net: Decimal  # sem o imposto
    deposits: int


_MAX_CDI_PCT = 1000
_NUBANK = "Nubank"
_BOX_ISSUER = re.compile(r"\b(NU FINANCEIRA|NU PAGAMENTOS|NUBANK)\b")
# Nos outros bancos, só o que vem com nome de caixinha: um CDB comum não é.
_BOX_NAME = re.compile(r"\b(CAIXINHAS?|COFRINHOS?|PORQUINHOS?)\b")
_MAX_BANK = 60


def _box_bank(row: Json) -> str | None:
    name, issuer = _text(row.get("name"), 200), _text(row.get("issuer"), 200)
    text = normalize(f"{name} {issuer}").upper()
    if _BOX_ISSUER.search(text):
        return _NUBANK
    if not _BOX_NAME.search(text):
        return None
    return (broker_in_file(issuer or name) or "Outro banco")[:_MAX_BANK]


def read_boxes(rows: list[Json]) -> list[BankBoxes]:
    """O dinheiro das caixinhas, somado por banco e taxa. No Nubank, cada depósito vem como um CDB
    da Nu Financeira, sem o nome da caixinha; nos outros, vale o que tem nome de caixinha.
    `amount` é o bruto e `balance`, o líquido."""
    sums: dict[tuple[str, Decimal | None], tuple[Decimal, Decimal, int]] = {}
    for row in rows:
        bank = _box_bank(row)
        if (
            row.get("type") != "FIXED_INCOME"
            or row.get("status") == "TOTAL_WITHDRAWAL"
            or bank is None
        ):
            continue
        net, gross = _quantity(row.get("balance")), _quantity(row.get("amount"))
        gross = gross if gross is not None else net
        if not gross:
            continue
        rate = _quantity(row.get("rate")) if row.get("rateType") == "CDI" else None
        rate = (
            rate.quantize(Decimal("0.0001"))
            if rate is not None and 0 < rate <= _MAX_CDI_PCT
            else None
        )
        before = sums.get((bank, rate), (Decimal(0), Decimal(0), 0))
        sums[bank, rate] = (
            before[0] + gross,
            before[1] + (gross if net is None else net),
            before[2] + 1,
        )
    cent = Decimal("0.01")
    return [
        BankBoxes(bank, rate, gross.quantize(cent), net.quantize(cent), count)
        for (bank, rate), (gross, net, count) in sums.items()
    ]


def _quantity(raw: object) -> Decimal | None:
    if isinstance(raw, bool) or not isinstance(raw, (int, Decimal)):
        return None
    value = Decimal(raw)
    return value if value.is_finite() and 0 <= value < _LIMIT else None


def read_accounts(item: Json, rows: list[Json]) -> list[BankAccount]:
    """As contas e os cartões que o app sabe receber, na ordem da Pluggy."""
    connector = item.get("connector")
    bank = _text(connector.get("name"), _MAX_NAME) if isinstance(connector, dict) else ""
    found = []
    for row in rows:
        try:
            external = UUID(str(row.get("id")))
        except ValueError:
            continue
        kind = _kind(row)
        currency = row.get("currencyCode")
        if kind is None or not isinstance(currency, str) or currency not in _CURRENCIES:
            continue
        own = _text(row.get("marketingName"), _MAX_NAME) or _text(row.get("name"), _MAX_NAME)
        name = own if bank.casefold() in _NOT_A_BANK or not bank else bank
        card = row.get("creditData") if kind is AccountKind.CREDIT_CARD else None
        card = card if isinstance(card, dict) else {}
        found.append(
            BankAccount(
                external,
                kind,
                name or "Banco",
                institution_of(bank, own),
                currency,
                None if kind is AccountKind.CREDIT_CARD else _money(row.get("balance")),
                _month_day(card.get("balanceCloseDate")),
                _month_day(card.get("balanceDueDate")),
            )
        )
    return found


def _kind(row: Json) -> AccountKind | None:
    if row.get("type") == "CREDIT":
        return AccountKind.CREDIT_CARD
    if row.get("type") != "BANK":
        return None
    savings = row.get("subtype") == "SAVINGS_ACCOUNT"
    return AccountKind.SAVINGS if savings else AccountKind.CHECKING


def _month_day(raw: object) -> int | None:
    day = _day(raw)
    return day.day if day else None


def read_statement(
    account: BankAccount, rows: list[Json], *, since: date, today: date
) -> tuple[OfxStatement, int]:
    """O extrato de `since` até hoje e quantas linhas não deu para ler."""
    card = account.kind is AccountKind.CREDIT_CARD
    items: list[OfxTransaction] = []
    unread = 0
    for row in rows:
        day = _day(row.get("date"))
        if day is not None and not since <= day <= today:
            continue
        if row.get("status") == "PENDING" and (not card or _still_ahead(row, today)):
            continue
        amount = _amount(row, account)
        try:
            key = str(UUID(str(row.get("id"))))
        except ValueError:
            key = None
        if day is None or amount is None or key is None:
            unread += 1
            continue
        if amount == 0:
            continue
        text = _text(row.get("description"), _MAX_TEXT) or _text(
            row.get("descriptionRaw"), _MAX_TEXT
        )
        kind = "DEBIT" if amount < 0 else "CREDIT"
        items.append(
            OfxTransaction(key, day, amount, _with_installment(text or "Lançamento", row), kind)
        )
    items.sort(key=lambda item: item.posted)
    return (
        OfxStatement(
            kind="card" if card else "bank",
            currency=account.currency,
            balance=account.balance,
            balance_date=today if account.balance is not None else None,
            transactions=items,
        ),
        unread,
    )


def _amount(row: Json, account: BankAccount) -> Decimal | None:
    raw = row.get("amount")
    if row.get("currencyCode") not in {None, account.currency}:
        raw = row.get("amountInAccountCurrency")
    value = _money(raw)
    if value is None:
        return None
    if account.kind is AccountKind.CREDIT_CARD:
        return -value
    # Na conta o tipo diz o sentido; o sinal só confirma.
    if row.get("type") == "DEBIT":
        return -abs(value)
    return abs(value) if row.get("type") == "CREDIT" else value


def _still_ahead(row: Json, today: date) -> bool:
    """Parcela que ainda vai cair: a Pluggy não diz com que data ela vem, então vale a conta
    pelo dia da compra."""
    details = row.get("creditCardMetadata")
    if not isinstance(details, dict):
        return False
    number, bought = details.get("installmentNumber"), _day(details.get("purchaseDate"))
    if not isinstance(number, int) or bought is None:
        return False
    months = (today.year - bought.year) * 12 + today.month - bought.month
    return number - 1 > months


def _with_installment(text: str, row: Json) -> str:
    details = row.get("creditCardMetadata")
    if not isinstance(details, dict) or read_installment(text) is not None:
        return text
    number, total = details.get("installmentNumber"), details.get("totalInstallments")
    if (
        isinstance(number, int)
        and isinstance(total, int)
        and 1 <= number <= total
        and 1 < total <= MAX_INSTALLMENTS
    ):
        return f"{text} PARCELA {number}/{total}"
    return text
