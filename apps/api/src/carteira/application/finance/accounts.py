"""Contas e categorias de Finanças (ADR 0014), sempre da pessoa da sessão.

- Conta: apelido, instituição, tipo, moeda, saldo inicial numa data. O número da conta
  (opcional) vira HMAC para reconhecer o OFX e os 4 últimos dígitos, cifrados, para a
  tela. Saldo = saldo inicial + lançamentos a partir da data dele.
- Apagar conta com lançamentos pede a palavra de confirmação (a ação apaga o extrato).
- Categorias padrão entram no primeiro acesso; apagar uma leva lançamentos e regras para
  a de sobra do mesmo tipo (Outros / Outras receitas), que não pode ser apagada.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from carteira.adapters.persistence.models import FinanceAccountRow, FinanceCategoryRow
from carteira.application.finance.categorize import unlink_groups
from carteira.application.finance.context import (
    LAST4,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.holdings import looks_like_account
from carteira.application.limits import require_room
from carteira.domain.errors import DomainError
from carteira.domain.finance.accounts import AccountKind, Institution
from carteira.domain.finance.categories import (
    ADJUSTMENT_CATEGORY,
    DEFAULT_CATEGORIES,
    OWED_CATEGORY,
    CategoryKind,
    fallback_name,
)
from carteira.domain.finance.nature import default_nature
from carteira.domain.ledger import require_business_date
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.profile import clean_label

MAX_ACCOUNTS = 30
MAX_CATEGORIES = 100
DELETE_WORD = "APAGAR"
_NUMBER = re.compile(r"\d{4,20}")
_MAX_NAME = 60
_MAX_CATEGORY = 40
_LAST_DAY = 31


class InvalidFinanceInputError(DomainError):
    """Nome, número ou data fora do formato."""


@dataclass(frozen=True, slots=True)
class AccountInput:
    name: str
    institution: Institution
    kind: AccountKind
    currency: Currency
    opening_balance: Decimal
    opening_date: date
    number: str | None = None  # só dígitos; vira HMAC e os 4 últimos cifrados
    clear_number: bool = False  # esquecer o número (digitado errado, conta trocada)
    closing_day: int | None = None  # cartão: dia do fechamento (1 a 31)
    due_day: int | None = None  # cartão: dia do vencimento (1 a 31)
    credit_limit: Decimal | None = None
    payment_account_id: uuid.UUID | None = None  # conta que paga a fatura


class AccountSource(StrEnum):
    """De onde vem o que está na conta."""

    BANK = "bank"  # ligada ao Open Finance: não se apaga enquanto estiver
    BANK_OFF = "bank_off"  # veio do Open Finance, já desligada
    FILE = "file"  # extrato ou planilha
    MANUAL = "manual"


@dataclass(frozen=True, slots=True)
class AccountView:
    id: uuid.UUID
    name: str
    institution: Institution
    kind: AccountKind
    currency: Currency
    opening_balance: Money
    opening_date: date
    last4: str | None
    balance: Money
    bank_balance: Money | None
    bank_balance_date: date | None
    archived: bool
    transactions: int
    closing_day: int | None = None
    due_day: int | None = None
    credit_limit: Money | None = None
    payment_account_id: uuid.UUID | None = None
    source: AccountSource = AccountSource.MANUAL


@dataclass(frozen=True, slots=True)
class CategoryView:
    id: uuid.UUID
    kind: CategoryKind
    name: str
    fallback: bool  # a de sobra do tipo (não se apaga)
    neutral: bool = False  # fora dos totais de gasto e receita
    nature: str | None = None  # para que serve o gasto


def clean_name(raw: str, limit: int) -> str:
    try:
        name = clean_label(raw, limit)
    except DomainError:
        raise InvalidFinanceInputError("Nome inválido.") from None
    if not name:
        raise InvalidFinanceInputError("Informe um nome.")
    if looks_like_account(name):
        raise InvalidFinanceInputError(
            "O nome não pode ter número de agência, conta ou cartão: use o campo do número, "
            "que fica cifrado."
        )
    return name


def _digits(raw: str) -> str:
    digits = "".join(char for char in raw if char.isdigit())
    if not _NUMBER.fullmatch(digits):
        raise InvalidFinanceInputError("Número da conta: de 4 a 20 dígitos.")
    return digits


def account_mac(fin: Finance, number: str) -> str:
    """HMAC do número sem zeros à esquerda: "0012345-6" e "12345-6" são a mesma conta."""
    return fin.mac("finance-account-number", _digits(number).lstrip("0") or "0")


def _account_or_raise(fin: Finance, account_id: uuid.UUID) -> FinanceAccountRow:
    row = fin.repo.account(fin.user_id, account_id)
    if row is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    return row


def list_accounts(fin: Finance) -> list[AccountView]:
    totals = fin.repo.account_totals(fin.user_id)
    linked = {link.account_id for link in fin.repo.bank_links(fin.user_id)}
    origins = fin.repo.account_origins(fin.user_id)
    return [
        _view(
            fin,
            row,
            *totals.get(row.id, (Decimal(0), 0)),
            AccountSource.BANK if row.id in linked else _source(origins.get(row.id, set())),
        )
        for row in fin.repo.accounts(fin.user_id)
    ]


def _source(origins: set[str]) -> AccountSource:
    if "bank" in origins:
        return AccountSource.BANK_OFF
    return AccountSource.FILE if origins & {"ofx", "table"} else AccountSource.MANUAL


def _view(
    fin: Finance, row: FinanceAccountRow, moved: Decimal, count: int, source: AccountSource
) -> AccountView:
    currency = Currency(row.currency)
    return AccountView(
        id=row.id,
        name=row.name,
        institution=Institution(row.institution),
        kind=AccountKind(row.kind),
        currency=currency,
        opening_balance=Money(row.opening_balance, currency),
        opening_date=row.opening_date,
        last4=fin.open(LAST4, row.number_last4) if row.number_last4 else None,
        balance=Money(row.opening_balance + moved, currency),
        bank_balance=Money(row.bank_balance, currency) if row.bank_balance is not None else None,
        bank_balance_date=row.bank_balance_date,
        archived=row.is_archived,
        transactions=count,
        closing_day=row.closing_day,
        due_day=row.due_day,
        credit_limit=Money(row.credit_limit, currency) if row.credit_limit is not None else None,
        payment_account_id=row.payment_account_id,
        source=source,
    )


def _check(data: AccountInput) -> str:
    require_business_date(data.opening_date, "data do saldo inicial")
    if abs(data.opening_balance) >= Decimal("1e15") or data.opening_balance != round(
        data.opening_balance, 2
    ):
        raise InvalidFinanceInputError("Saldo inicial fora do intervalo (até 2 casas).")
    card = data.kind is AccountKind.CREDIT_CARD
    days = (data.closing_day, data.due_day)
    if card and not all(day is not None and 1 <= day <= _LAST_DAY for day in days):
        raise InvalidFinanceInputError(
            "Cartão: informe os dias de fechamento e vencimento (1 a 31)."
        )
    limit = data.credit_limit
    if limit is not None and (limit <= 0 or limit >= Decimal("1e15") or limit != round(limit, 2)):
        raise InvalidFinanceInputError("Limite: valor positivo, até 2 casas.")
    return clean_name(data.name, _MAX_NAME)


def _card_fields(fin: Finance, row: FinanceAccountRow, data: AccountInput) -> None:
    """Campos de cartão (só em cartão). A conta que paga a fatura é da pessoa, não é
    cartão e tem a mesma moeda."""
    if data.kind is not AccountKind.CREDIT_CARD:
        row.closing_day = row.due_day = None
        row.credit_limit = row.payment_account_id = None
        return
    row.closing_day, row.due_day, row.credit_limit = (
        data.closing_day,
        data.due_day,
        data.credit_limit,
    )
    payer = None
    if data.payment_account_id is not None:
        payer = fin.repo.account(fin.user_id, data.payment_account_id)
        if payer is None:
            raise FinanceNotFoundError("Conta que paga a fatura não encontrada.")
        if payer.kind == AccountKind.CREDIT_CARD.value or payer.currency != data.currency.value:
            raise InvalidFinanceInputError(
                "A fatura é paga por uma conta (não cartão) da mesma moeda."
            )
    row.payment_account_id = payer.id if payer else None


def create_account(fin: Finance, data: AccountInput) -> uuid.UUID:
    name = _check(data)
    fin.repo.lock_user(fin.user_id)
    require_room(fin.repo.count_accounts(fin.user_id), 1, MAX_ACCOUNTS)
    _unique_name(fin, name, None)
    row = FinanceAccountRow(
        user_id=fin.user_id,
        name=name,
        institution=data.institution.value,
        kind=data.kind.value,
        currency=data.currency.value,
        opening_balance=data.opening_balance,
        opening_date=data.opening_date,
    )
    _card_fields(fin, row, data)
    if data.number:
        _set_number(fin, row, data.number)
    fin.repo.add_account(row)
    fin.audit.record(fin.user_id, "finance.account_created", f"conta {data.institution.value}")
    return row.id


def _set_number(fin: Finance, row: FinanceAccountRow, number: str) -> None:
    digits = _digits(number)
    mac = account_mac(fin, digits)
    owner = fin.repo.account_by_mac(fin.user_id, mac)
    if owner is not None and owner.id != row.id:
        raise FinanceConflictError(f"Esse número já é da conta {owner.name}.")
    row.number_mac = mac
    row.number_last4 = fin.seal(LAST4, digits[-4:])


def _unique_name(fin: Finance, name: str, account_id: uuid.UUID | None) -> None:
    for row in fin.repo.accounts(fin.user_id):
        if row.name.casefold() == name.casefold() and row.id != account_id:
            raise FinanceConflictError("Já existe uma conta com esse nome.")


def update_account(
    fin: Finance, account_id: uuid.UUID, data: AccountInput, *, archived: bool
) -> None:
    name = _check(data)
    fin.repo.lock_user(fin.user_id)
    row = _account_or_raise(fin, account_id)
    _unique_name(fin, name, account_id)
    used = fin.repo.has_transactions(fin.user_id, account_id)
    if data.currency.value != row.currency and used:
        raise FinanceConflictError("A moeda só muda numa conta sem lançamentos.")
    if (data.kind is AccountKind.CREDIT_CARD) != (
        row.kind == AccountKind.CREDIT_CARD.value
    ) and used:
        raise FinanceConflictError("Conta com lançamentos não vira cartão (nem o contrário).")
    if data.payment_account_id == account_id:
        raise InvalidFinanceInputError("O cartão não paga a própria fatura.")
    if data.kind.value != row.kind or data.currency.value != row.currency:
        # Virou cartão ou mudou de moeda: deixa de pagar a fatura dos cartões.
        for card in fin.repo.accounts(fin.user_id):
            if card.payment_account_id == account_id:
                card.payment_account_id = None
    row.name = name
    row.institution = data.institution.value
    row.kind = data.kind.value
    row.currency = data.currency.value
    row.opening_balance = data.opening_balance
    row.opening_date = data.opening_date
    row.is_archived = archived
    _card_fields(fin, row, data)
    if data.clear_number:
        row.number_mac = row.number_last4 = None
    elif data.number:
        _set_number(fin, row, data.number)
    fin.audit.record(fin.user_id, "finance.account_updated", f"conta {row.institution}")


def rename_account(fin: Finance, account_id: uuid.UUID, name: str) -> None:
    """Só o nome: o resto da conta fica como está."""
    clean = clean_name(name, _MAX_NAME)
    fin.repo.lock_user(fin.user_id)
    row = _account_or_raise(fin, account_id)
    _unique_name(fin, clean, account_id)
    if row.name != clean:
        row.name = clean
        fin.audit.record(fin.user_id, "finance.account_updated", f"conta {row.institution}")


def delete_account(fin: Finance, account_id: uuid.UUID, confirmation: str | None) -> None:
    fin.repo.lock_user(fin.user_id)
    row = _account_or_raise(fin, account_id)
    if any(link.account_id == account_id for link in fin.repo.bank_links(fin.user_id)):
        raise FinanceConflictError(
            "Esta conta está ligada ao Open Finance. Desligue-a na aba Bancos antes de apagar; "
            "para só escondê-la, arquive."
        )
    if fin.repo.has_transactions(fin.user_id, account_id) and confirmation != DELETE_WORD:
        raise FinanceConflictError(
            f"A conta tem lançamentos. Para apagar tudo, digite {DELETE_WORD}; "
            "para só escondê-la, arquive."
        )
    # O outro lado de cada transferência desta conta volta a contar (e às regras).
    groups = {
        item.transfer_id
        for item in fin.repo.transactions_where(fin.user_id, account_id=account_id)
        if item.transfer_id is not None
    }
    unlink_groups(fin, groups)
    for card in fin.repo.accounts(fin.user_id):
        if card.payment_account_id == account_id:
            card.payment_account_id = None  # a conta que pagava a fatura saiu
    fin.repo.delete_account(fin.user_id, account_id)
    fin.audit.record(fin.user_id, "finance.account_deleted", f"conta {row.institution}")


# --- Categorias ---------------------------------------------------------------------


def ensure_categories(fin: Finance) -> None:
    if fin.repo.count_categories(fin.user_id) == 0:
        fin.repo.add_categories(
            fin.user_id, [(item.kind.value, item.name) for item in DEFAULT_CATEGORIES]
        )
        for row in fin.repo.categories(fin.user_id):
            if row.kind == CategoryKind.EXPENSE:
                row.nature = default_nature(row.name)


def list_categories(fin: Finance) -> list[CategoryView]:
    ensure_categories(fin)
    return [_category_view(row) for row in fin.repo.categories(fin.user_id)]


def _category_view(row: FinanceCategoryRow) -> CategoryView:
    kind = CategoryKind(row.kind)
    fallback = row.name == fallback_name(kind)
    return CategoryView(row.id, kind, row.name, fallback, row.is_neutral, row.nature)


def category_or_raise(fin: Finance, category_id: uuid.UUID) -> FinanceCategoryRow:
    row = fin.repo.category(fin.user_id, category_id)
    if row is None:
        raise FinanceNotFoundError("Categoria não encontrada.")
    return row


def _unique_category(fin: Finance, kind: CategoryKind, name: str, skip: uuid.UUID | None) -> None:
    for row in fin.repo.categories(fin.user_id):
        if row.kind == kind.value and row.name.casefold() == name.casefold() and row.id != skip:
            raise FinanceConflictError("Já existe uma categoria com esse nome.")


def create_category(fin: Finance, kind: CategoryKind, raw_name: str) -> uuid.UUID:
    name = clean_name(raw_name, _MAX_CATEGORY)
    fin.repo.lock_user(fin.user_id)
    ensure_categories(fin)
    require_room(fin.repo.count_categories(fin.user_id), 1, MAX_CATEGORIES)
    _unique_category(fin, kind, name, None)
    fin.repo.add_categories(fin.user_id, [(kind.value, name)])
    created = next(
        row
        for row in fin.repo.categories(fin.user_id)
        if row.kind == kind.value and row.name == name
    )
    fin.audit.record(fin.user_id, "finance.category_created", kind.value)
    return created.id


def rename_category(fin: Finance, category_id: uuid.UUID, raw_name: str) -> None:
    name = clean_name(raw_name, _MAX_CATEGORY)
    fin.repo.lock_user(fin.user_id)
    row = category_or_raise(fin, category_id)
    kind = CategoryKind(row.kind)
    if row.name == fallback_name(kind):
        raise FinanceConflictError("A categoria de sobra não muda de nome.")
    _refuse_adjustment(row)
    _unique_category(fin, kind, name, category_id)
    row.name = name
    fin.audit.record(fin.user_id, "finance.category_renamed", kind.value)


def _refuse_adjustment(row: FinanceCategoryRow) -> None:
    """Sem isto, um ajuste de saldo viraria gasto ou renda sem ninguém perceber."""
    if row.name == ADJUSTMENT_CATEGORY and row.is_neutral:
        raise FinanceConflictError("Esta categoria guarda os ajustes de saldo e não muda.")


def set_category_neutral(fin: Finance, category_id: uuid.UUID, *, neutral: bool) -> None:
    """Liga ou desliga "não conta nos totais". A de sobra sempre conta."""
    fin.repo.lock_user(fin.user_id)
    row = category_or_raise(fin, category_id)
    if neutral and row.name in {fallback_name(CategoryKind(row.kind)), OWED_CATEGORY}:
        # "Para terceiros" precisa contar: o saldo dela é o "Te devem".
        raise FinanceConflictError("Esta categoria sempre conta nos totais.")
    if not neutral:
        _refuse_adjustment(row)
    row.is_neutral = neutral
    fin.audit.record(fin.user_id, "finance.category_totals", row.kind)


def delete_category(fin: Finance, category_id: uuid.UUID) -> None:
    """Lançamentos e regras vão para a de sobra do mesmo tipo; nada some."""
    fin.repo.lock_user(fin.user_id)
    row = category_or_raise(fin, category_id)
    kind = CategoryKind(row.kind)
    if row.name == fallback_name(kind):
        raise FinanceConflictError("A categoria de sobra não pode ser apagada.")
    _refuse_adjustment(row)
    fin.repo.add_categories(fin.user_id, [(kind.value, fallback_name(kind))])
    target = next(
        item
        for item in fin.repo.categories(fin.user_id)
        if item.kind == kind.value and item.name == fallback_name(kind)
    )
    fin.repo.move_category(fin.user_id, category_id, target.id)
    fin.repo.delete_category(fin.user_id, category_id)
    fin.audit.record(fin.user_id, "finance.category_deleted", kind.value)
