"""Finanças (ADR 0014): contas, categorias, lançamentos, regras, transferências, OFX e
resumo do mês. Sempre da pessoa da sessão (não da carteira de investimentos); recurso de
outra pessoa = 404. Anti-CSRF (`require_web_client`) no roteador inteiro, GET incluído.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field, ValidationError

from carteira.adapters.connectors.finance_table.parser import TableMapping
from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.repositories import AuditRepository, UserRepository
from carteira.api.deps import (
    CurrentUserId,
    DbSession,
    Today,
    app_settings,
    audit,
    require_web_client,
    users,
)
from carteira.api.formatting import money_out
from carteira.api.report_gate import (
    ReportBusyError,
    ReportGate,
    get_finance_gate,
    get_finance_suggestions_gate,
)
from carteira.api.routes.portfolio import MAX_UPLOAD_BYTES
from carteira.application.finance import accounts as account_cases
from carteira.application.finance import budget_groups as group_cases
from carteira.application.finance import budgets as budget_cases
from carteira.application.finance import cards as card_cases
from carteira.application.finance import forecasts as forecast_cases
from carteira.application.finance import imports as import_cases
from carteira.application.finance import reconciliation as reconciliation_cases
from carteira.application.finance import rules as rule_cases
from carteira.application.finance import suggestions as suggestion_cases
from carteira.application.finance import summary as summary_cases
from carteira.application.finance import tags as tag_cases
from carteira.application.finance import transactions as tx_cases
from carteira.application.finance.categorize import rules
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.entry_changes import entry_changes
from carteira.application.finance.receivables import total_owed
from carteira.core.config import Settings
from carteira.core.crypto import DecryptionError, master_key_ready
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.finance.accounts import AccountKind, Institution
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.guide import category_help
from carteira.domain.finance.payment_way import PaymentWay
from carteira.domain.finance.rules import Rule
from carteira.domain.finance.trends import Comparison, Lifestyle
from carteira.domain.money import Currency

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])
Users = Annotated[UserRepository, Depends(users)]
AppSettings = Annotated[Settings, Depends(app_settings)]
Audit = Annotated[AuditRepository, Depends(audit)]
_MONTH = r"^\d{4}-\d{2}$"
_SUGGESTION_DAYS = 120


def finance(
    user_id: CurrentUserId,
    db: DbSession,
    user_repo: Users,
    audit_repo: Audit,
    settings: AppSettings,
) -> Finance:
    """Os casos de uso de Finanças com a chave da pessoa (503 sem a chave mestra)."""
    key = settings.app_master_key.get_secret_value()
    if not master_key_ready(key):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Finanças cifra as descrições e precisa da chave de cifra do servidor "
            "(APP_MASTER_KEY). Configure-a e reinicie a API.",
        )
    return Finance(FinanceRepository(db), user_repo, audit_repo, settings.keys, user_id)


Fin = Annotated[Finance, Depends(finance)]


def _domain_error(exc: DomainError) -> HTTPException:
    """Erro de domínio vira 404, 409 ou 422 sem dado nenhum além da mensagem."""
    if isinstance(exc, FinanceNotFoundError):
        return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    if isinstance(exc, FinanceConflictError):
        return HTTPException(status.HTTP_409_CONFLICT, str(exc))
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


@contextmanager
def finance_errors() -> Iterator[None]:
    """Erros de domínio viram 404, 409 ou 422 sem dado nenhum além da mensagem."""
    try:
        yield
    except (FinanceNotFoundError, FinanceConflictError) as exc:
        raise _domain_error(exc) from None
    except DecryptionError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "A chave de cifra do servidor (APP_MASTER_KEY) mudou: os dados de Finanças não abrem.",
        ) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except ArithmeticError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valor fora do intervalo aceito."
        ) from None


def finance_id(raw: str, what: str) -> uuid.UUID:
    """`what` é a frase inteira ("Conta não encontrada.")."""
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, what) from None


_FIRST_YEAR, _LAST_YEAR = 1971, 2099


def calendar_month(raw: str) -> YearMonth:
    """Mês de resumo ou orçamento: fora de 1971 a 2099 é erro de validação (perto dos
    limites do calendário, as contas de datas estouram)."""
    try:
        month = YearMonth.parse(raw)
    except DomainError:
        month = None
    if month is None or not _FIRST_YEAR <= month.year <= _LAST_YEAR:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Mês fora do calendário aceito.")
    return month


@contextmanager
def finance_slot(gate: ReportGate, user_id: uuid.UUID) -> Iterator[None]:
    """Uma leitura pesada de Finanças por pessoa (429) e poucas no processo (503)."""
    try:
        with gate.slot(user_id):
            yield
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "Ainda carregando o pedido anterior."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None


Gate = Annotated[ReportGate, Depends(get_finance_gate)]


Amount = Annotated[Decimal, Field(max_digits=15, decimal_places=2)]


# --- Contas -------------------------------------------------------------------------


class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    institution: Institution
    kind: AccountKind = AccountKind.CHECKING
    currency: Literal["BRL", "USD"] = "BRL"
    opening_balance: Amount = Decimal(0)
    opening_date: date
    number: str | None = Field(default=None, max_length=30)
    clear_number: bool = False
    archived: bool = False
    closing_day: int | None = Field(default=None, ge=1, le=31)
    due_day: int | None = Field(default=None, ge=1, le=31)
    credit_limit: Amount | None = None
    payment_account_id: uuid.UUID | None = None

    def to_input(self) -> account_cases.AccountInput:
        return account_cases.AccountInput(
            name=self.name,
            institution=self.institution,
            kind=self.kind,
            currency=Currency(self.currency),
            opening_balance=self.opening_balance,
            opening_date=self.opening_date,
            number=self.number or None,
            clear_number=self.clear_number,
            closing_day=self.closing_day,
            due_day=self.due_day,
            credit_limit=self.credit_limit,
            payment_account_id=self.payment_account_id,
        )


class AccountOut(BaseModel):
    id: uuid.UUID
    name: str
    institution: str
    kind: str
    currency: str
    opening_balance: str
    opening_date: date
    last4: str | None
    balance: str
    bank_balance: str | None
    bank_balance_date: date | None
    archived: bool
    transactions: int
    closing_day: int | None
    due_day: int | None
    credit_limit: str | None
    payment_account_id: uuid.UUID | None
    source: account_cases.AccountSource


class CreatedOut(BaseModel):
    id: uuid.UUID


class DeleteAccountIn(BaseModel):
    confirmation: str | None = Field(default=None, max_length=20)


def _account_out(item: account_cases.AccountView) -> AccountOut:
    return AccountOut(
        id=item.id,
        name=item.name,
        institution=item.institution.value,
        kind=item.kind.value,
        currency=item.currency.value,
        opening_balance=money_out(item.opening_balance),
        opening_date=item.opening_date,
        last4=item.last4,
        balance=money_out(item.balance),
        bank_balance=money_out(item.bank_balance) if item.bank_balance else None,
        bank_balance_date=item.bank_balance_date,
        archived=item.archived,
        transactions=item.transactions,
        closing_day=item.closing_day,
        due_day=item.due_day,
        credit_limit=money_out(item.credit_limit) if item.credit_limit else None,
        payment_account_id=item.payment_account_id,
        source=item.source,
    )


@router.get("/accounts")
def list_accounts(fin: Fin) -> list[AccountOut]:
    with finance_errors():
        return [_account_out(item) for item in account_cases.list_accounts(fin)]


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
def create_account(body: AccountIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=account_cases.create_account(fin, body.to_input()))


@router.put("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_account(account_id: str, body: AccountIn, fin: Fin) -> Response:
    with finance_errors():
        account_cases.update_account(
            fin,
            finance_id(account_id, "Conta não encontrada."),
            body.to_input(),
            archived=body.archived,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class AccountNameIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@router.put("/accounts/{account_id}/name", status_code=status.HTTP_204_NO_CONTENT)
def rename_account(account_id: str, body: AccountNameIn, fin: Fin) -> Response:
    with finance_errors():
        account_cases.rename_account(
            fin, finance_id(account_id, "Conta não encontrada."), body.name
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: str, fin: Fin, body: DeleteAccountIn | None = None) -> Response:
    with finance_errors():
        account_cases.delete_account(
            fin,
            finance_id(account_id, "Conta não encontrada."),
            body.confirmation if body else None,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Categorias ---------------------------------------------------------------------


class CategoryIn(BaseModel):
    kind: CategoryKind
    name: str = Field(min_length=1, max_length=40)


class CategoryNameIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class CategoryOut(BaseModel):
    id: uuid.UUID
    kind: str
    name: str
    fallback: bool
    neutral: bool  # fora dos totais de gasto e receita
    nature: str | None  # para que serve o gasto (essencial, estilo de vida…)
    help: str | None  # quando usar; nulo na que a pessoa criou


@router.get("/categories")
def list_categories(fin: Fin) -> list[CategoryOut]:
    with finance_errors():
        return [
            CategoryOut(
                id=c.id,
                kind=c.kind.value,
                name=c.name,
                fallback=c.fallback,
                neutral=c.neutral,
                nature=c.nature,
                help=category_help(c.kind, c.name),
            )
            for c in account_cases.list_categories(fin)
        ]


@router.post("/categories", status_code=status.HTTP_201_CREATED)
def create_category(body: CategoryIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=account_cases.create_category(fin, body.kind, body.name))


@router.patch("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def rename_category(category_id: str, body: CategoryNameIn, fin: Fin) -> Response:
    with finance_errors():
        account_cases.rename_category(
            fin, finance_id(category_id, "Categoria não encontrada."), body.name
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class NeutralIn(BaseModel):
    neutral: bool


@router.put("/categories/{category_id}/neutral", status_code=status.HTTP_204_NO_CONTENT)
def set_category_neutral(category_id: str, body: NeutralIn, fin: Fin) -> Response:
    """Categoria fora dos totais (dinheiro que foi para investimentos): não é gasto nem
    receita; o saldo das contas continua contando."""
    with finance_errors():
        account_cases.set_category_neutral(
            fin, finance_id(category_id, "Categoria não encontrada."), neutral=body.neutral
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: str, fin: Fin) -> Response:
    with finance_errors():
        account_cases.delete_category(fin, finance_id(category_id, "Categoria não encontrada."))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Lançamentos --------------------------------------------------------------------


class TransactionIn(BaseModel):
    account_id: uuid.UUID
    posted_on: date
    amount: Amount
    description: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=500)
    category_id: uuid.UUID | None = None

    def to_input(self) -> tx_cases.TransactionInput:
        return tx_cases.TransactionInput(
            account_id=self.account_id,
            posted_on=self.posted_on,
            amount=self.amount,
            description=self.description,
            note=self.note,
            category_id=self.category_id,
        )


class CategorizeIn(BaseModel):
    category_id: uuid.UUID | None
    note: str | None = Field(default=None, max_length=500)
    change_note: bool = False


class RuleFromIn(BaseModel):
    """ "Aplicar a parecidos": a categoria no lançamento e a regra para os outros."""

    transaction_id: uuid.UUID
    category_id: uuid.UUID
    pattern: str | None = Field(default=None, max_length=60)
    details: bool = False  # a regra leva também o nome e as etiquetas dele


class CategorizeOut(BaseModel):
    rule_id: uuid.UUID | None
    recategorized: int


class PartOut(BaseModel):
    category_id: uuid.UUID
    subcategory_id: uuid.UUID | None
    amount: str


class InstallmentOut(BaseModel):
    number: int
    total: int


class TransactionOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    posted_on: date
    amount: str
    currency: str
    description: str
    # O nome que a pessoa deu (nulo = vale a descrição).
    title: str | None
    note: str | None
    category_id: uuid.UUID | None
    category_source: str | None
    origin: str
    import_id: uuid.UUID | None
    transfer_id: uuid.UUID | None
    tags: list[str]
    reconciled: bool
    # Quanto deste lançamento está ligado a um reembolso ("0.00" = nada).
    reimbursed: str
    # Gasto dividido: a parte da pessoa, sem sinal (nulo = não dividido).
    own_share: str | None
    subcategory_id: uuid.UUID | None
    # Gasto fixo (nulo = vale o da subcategoria).
    is_fixed: bool | None
    # O que é de outra categoria; o resto fica na do lançamento.
    parts: list[PartOut]
    installment: InstallmentOut | None
    # Cartão: primeiro dia do mês em que vence a fatura desta compra.
    invoice: date | None
    # Quando aconteceu de verdade, se a pessoa disse; não muda total.
    reference_on: date | None
    # O que a pessoa quer rever depois, o dia (se disse) e quem tem a ver com ele.
    reminder: str | None
    reminder_on: date | None
    paid_with: PaymentWay | None  # a que a pessoa disse
    related: list[str]


def transaction_out(item: tx_cases.TransactionView) -> TransactionOut:
    return TransactionOut(
        id=item.id,
        account_id=item.account_id,
        posted_on=item.posted_on,
        amount=money_out(item.amount),
        currency=item.amount.currency.value,
        description=item.description,
        title=item.title,
        note=item.note,
        category_id=item.category_id,
        category_source=item.category_source,
        origin=item.origin,
        import_id=item.import_id,
        transfer_id=item.transfer_id,
        tags=list(item.tags),
        reconciled=item.reconciled,
        reimbursed=f"{item.reimbursed:.2f}",
        own_share=None if item.own_share is None else f"{item.own_share:.2f}",
        subcategory_id=item.subcategory_id,
        is_fixed=item.is_fixed,
        parts=[
            PartOut(
                category_id=p.category_id, subcategory_id=p.subcategory_id, amount=f"{p.amount:.2f}"
            )
            for p in item.parts
        ],
        installment=InstallmentOut(number=item.installment[0], total=item.installment[1])
        if item.installment
        else None,
        invoice=item.invoice,
        reference_on=item.reference_on,
        reminder=item.reminder,
        reminder_on=item.reminder_on,
        paid_with=PaymentWay(item.paid_with) if item.paid_with else None,
        related=list(item.related),
    )


class TitleIn(BaseModel):
    # Vazio ou nulo volta ao texto do banco.
    title: Annotated[str, Field(max_length=tx_cases.MAX_TITLE)] | None


class MarksIn(BaseModel):
    tags: list[Annotated[str, Field(max_length=60)]] = Field(max_length=20)
    reconciled: bool = False


class TagTotalOut(BaseModel):
    tag: str
    currency: str
    spent: str
    received: str
    count: int


@router.put("/transactions/{transaction_id}/marks", status_code=status.HTTP_204_NO_CONTENT)
def set_marks(transaction_id: str, body: MarksIn, fin: Fin) -> Response:
    with finance_errors():
        tag_cases.set_marks(
            fin,
            finance_id(transaction_id, "Lançamento não encontrado."),
            body.tags,
            reconciled=body.reconciled,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/transactions/{transaction_id}/title", status_code=status.HTTP_204_NO_CONTENT)
def set_title(transaction_id: str, body: TitleIn, fin: Fin) -> Response:
    with finance_errors():
        tx_cases.set_title(
            fin, finance_id(transaction_id, "Lançamento não encontrado."), body.title
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class InvoiceIn(BaseModel):
    # Nulo volta à fatura do dia do fechamento.
    month: Annotated[str, Field(pattern=r"^\d{4}-\d{2}$")] | None


@router.put("/transactions/{transaction_id}/invoice", status_code=status.HTTP_204_NO_CONTENT)
def set_invoice(transaction_id: str, body: InvoiceIn, fin: Fin) -> Response:
    """Em que fatura a compra no cartão caiu: a do fechamento ou uma vizinha."""
    with finance_errors():
        tx_cases.set_invoice(
            fin,
            finance_id(transaction_id, "Lançamento não encontrado."),
            None if body.month is None else calendar_month(body.month),
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/tags")
def tag_totals(
    fin: Fin, year: Annotated[int, Query(ge=_FIRST_YEAR, le=_LAST_YEAR)]
) -> list[TagTotalOut]:
    """Quanto saiu e entrou por etiqueta no ano."""
    with finance_errors():
        return [
            TagTotalOut(
                tag=t.tag,
                currency=t.currency.value,
                spent=f"{t.spent:.2f}",
                received=f"{t.received:.2f}",
                count=t.count,
            )
            for t in tag_cases.tag_totals(fin, year)
        ]


@router.get("/transactions")
def list_transactions(
    *,
    fin: Fin,
    month: Annotated[str, Query(pattern=_MONTH)],
    account_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    uncategorized: bool = False,
    whole_year: bool = False,
) -> list[TransactionOut]:
    """Os lançamentos de um mês, ou do ano dele com `whole_year`. A busca por
    texto é feita no navegador: o texto procurado (às vezes um nome) não vai na URL nem
    no log de acesso."""
    # Sempre um mês ou um ano do calendário aceito: nunca decifra o histórico inteiro.
    period = calendar_month(month)
    start, end = period.first_day(), period.last_day()
    if whole_year:
        start, end = date(period.year, 1, 1), date(period.year, 12, 31)
    with finance_errors():
        items = tx_cases.list_transactions(
            fin,
            start=start,
            end=end,
            account_id=account_id,
            category_id=category_id,
            uncategorized=uncategorized,
        )
        return [transaction_out(item) for item in items]


@router.post("/transactions", status_code=status.HTTP_201_CREATED)
def create_transaction(body: TransactionIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=tx_cases.create_transaction(fin, body.to_input()))


class EntryChangeOut(BaseModel):
    changed_at: datetime
    field: str
    before: str | None
    after: str | None


@router.get("/transactions/{transaction_id}/changes")
def list_entry_changes(transaction_id: str, fin: Fin) -> list[EntryChangeOut]:
    """O que mudou no lançamento, do mais novo ao mais antigo."""
    with finance_errors():
        found = entry_changes(fin, finance_id(transaction_id, "Lançamento não encontrado."))
    return [
        EntryChangeOut(
            changed_at=one.changed_at, field=one.field, before=one.before, after=one.after
        )
        for one in found
    ]


@router.put("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_transaction(transaction_id: str, body: TransactionIn, fin: Fin) -> Response:
    with finance_errors():
        tx_cases.update_transaction(
            fin, finance_id(transaction_id, "Lançamento não encontrado."), body.to_input()
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def categorize(transaction_id: str, body: CategorizeIn, fin: Fin) -> Response:
    with finance_errors():
        tx_cases.categorize(
            fin,
            finance_id(transaction_id, "Lançamento não encontrado."),
            body.category_id,
            note=body.note,
            keep_note=not body.change_note,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(transaction_id: str, fin: Fin) -> Response:
    with finance_errors():
        tx_cases.delete_transaction(fin, finance_id(transaction_id, "Lançamento não encontrado."))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Regras -------------------------------------------------------------------------


class RuleOut(BaseModel):
    id: uuid.UUID
    pattern: str
    category_id: uuid.UUID
    account_id: uuid.UUID | None
    min_amount: str | None
    max_amount: str | None
    title: str | None
    subcategory_id: uuid.UUID | None
    tags: list[str]
    reconciled: bool


def rule_out(rule: Rule) -> RuleOut:
    return RuleOut(
        id=rule.id,
        pattern=rule.pattern,
        category_id=rule.category_id,
        account_id=rule.account_id,
        min_amount=str(rule.min_amount) if rule.min_amount is not None else None,
        max_amount=str(rule.max_amount) if rule.max_amount is not None else None,
        title=rule.title,
        subcategory_id=rule.subcategory_id,
        tags=list(rule.tags),
        reconciled=rule.reconciled,
    )


class RecategorizedOut(BaseModel):
    recategorized: int


@router.get("/rules")
def list_rules(fin: Fin) -> list[RuleOut]:
    with finance_errors():
        return [rule_out(rule) for rule in rules(fin)]


@router.post("/rules", status_code=status.HTTP_201_CREATED)
def rule_from(body: RuleFromIn, fin: Fin) -> CategorizeOut:
    """ "Aplicar a parecidos" (limite de alterações pesadas: percorre os lançamentos)."""
    with finance_errors():
        result = tx_cases.rule_from(
            fin, body.transaction_id, body.category_id, body.pattern, details=body.details
        )
    return CategorizeOut(rule_id=result.rule_id, recategorized=result.recategorized)


class RuleIn(BaseModel):
    """Regra feita na tela de regras (F3c): texto, categoria, conta e faixa opcionais."""

    pattern: str = Field(min_length=1, max_length=60)
    category_id: uuid.UUID
    account_id: uuid.UUID | None = None
    min_amount: Amount | None = Field(default=None, ge=0)
    max_amount: Amount | None = Field(default=None, ge=0)
    title: str | None = Field(default=None, max_length=tx_cases.MAX_TITLE)
    subcategory_id: uuid.UUID | None = None
    tags: list[Annotated[str, Field(max_length=60)]] = Field(default=[], max_length=20)
    reconciled: bool = False

    def to_draft(self) -> rule_cases.RuleDraft:
        return rule_cases.RuleDraft(
            pattern=self.pattern,
            category_id=self.category_id,
            account_id=self.account_id,
            min_amount=self.min_amount,
            max_amount=self.max_amount,
            title=self.title,
            subcategory_id=self.subcategory_id,
            tags=tuple(self.tags),
            reconciled=self.reconciled,
        )


class RuleExampleOut(BaseModel):
    posted_on: date
    description: str
    amount: str
    currency: str
    category_id: uuid.UUID | None


class RulePreviewOut(BaseModel):
    matched: int
    changed: int
    kept_manual: int
    examples: list[RuleExampleOut]


@router.post("/rules/manual", status_code=status.HTTP_201_CREATED)
def create_rule(body: RuleIn, fin: Fin) -> CategorizeOut:
    """Regra nova pela tela, aplicada aos lançamentos (limite de alterações pesadas)."""
    with finance_errors():
        result = rule_cases.create_rule(fin, body.to_draft())
    return CategorizeOut(rule_id=result.rule_id, recategorized=result.recategorized)


class RulePreviewIn(RuleIn):
    # Editando: testa a regra como ficaria (no lugar da atual).
    rule_id: uuid.UUID | None = None


@router.post("/rules/preview")
def preview_rule(body: RulePreviewIn, fin: Fin, gate: Gate) -> RulePreviewOut:
    """O que a regra faria, sem gravar: em quantos casa, quantos mudam, quantos ficam
    por escolha à mão e até 5 exemplos. POST com corpo: o texto e a faixa da regra (o
    texto é cifrado no banco) não vão para a URL nem para os logs de acesso. Decifra os
    lançamentos: uma leitura pesada por pessoa de cada vez (e o limite de alterações
    pesadas de `/finance/rules`)."""
    with finance_slot(gate, fin.user_id), finance_errors():
        result = rule_cases.preview_rule(fin, body.to_draft(), body.rule_id)
    return RulePreviewOut(
        matched=result.matched,
        changed=result.changed,
        kept_manual=result.kept_manual,
        examples=[
            RuleExampleOut(
                posted_on=e.posted_on,
                description=e.description,
                amount=money_out(e.amount),
                currency=e.amount.currency.value,
                category_id=e.category_id,
            )
            for e in result.examples
        ],
    )


@router.put("/rules/{rule_id}")
def update_rule(rule_id: str, body: RuleIn, fin: Fin) -> RecategorizedOut:
    with finance_errors():
        changed = rule_cases.update_rule(
            fin, finance_id(rule_id, "Regra não encontrada."), body.to_draft()
        )
    return RecategorizedOut(recategorized=changed)


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: str, fin: Fin) -> RecategorizedOut:
    with finance_errors():
        return RecategorizedOut(
            recategorized=tx_cases.delete_rule(fin, finance_id(rule_id, "Regra não encontrada."))
        )


# --- Transferências -----------------------------------------------------------------


class TransferIn(BaseModel):
    outgoing: uuid.UUID
    incoming: uuid.UUID


class TransferSuggestionOut(BaseModel):
    outgoing: TransactionOut
    incoming: TransactionOut


@router.get("/transfers/suggestions")
def transfer_suggestions(fin: Fin, today: Today) -> list[TransferSuggestionOut]:
    """Os pares dos últimos 120 dias (a janela limita o trabalho)."""
    with finance_errors():
        return [
            TransferSuggestionOut(
                outgoing=transaction_out(s.outgoing), incoming=transaction_out(s.incoming)
            )
            for s in tx_cases.transfer_suggestions(
                fin, start=today - timedelta(days=_SUGGESTION_DAYS), end=today
            )
        ]


@router.post("/transfers", status_code=status.HTTP_201_CREATED)
def link_transfer(body: TransferIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=tx_cases.link_transfer(fin, body.outgoing, body.incoming))


@router.delete("/transfers/{group}", status_code=status.HTTP_204_NO_CONTENT)
def unlink_transfer(group: str, fin: Fin) -> Response:
    with finance_errors():
        tx_cases.unlink_transfer(fin, finance_id(group, "Transferência não encontrada."))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Importação OFX -----------------------------------------------------------------


class LineErrorOut(BaseModel):
    line: int
    message: str


class RecurringMatchOut(BaseModel):
    """O lançamento que um recorrente já criou e que a linha do extrato parece ser."""

    description: str
    posted_on: date
    amount: str  # o do lançamento do recorrente (a linha pode diferir até 10%)


class PreviewRowOut(BaseModel):
    posted_on: date
    amount: str
    description: str
    category_id: uuid.UUID | None
    duplicate: bool
    transfer: bool = False  # lote: parece transferência entre contas da pessoa
    recurring: RecurringMatchOut | None = None  # a importação a deixa de fora, se a pessoa quiser
    automatic: bool = False  # a categoria é a que a pessoa sempre usa ali
    category_name: str = ""  # a que a planilha traz e a pessoa ainda não tem


class MappingIn(BaseModel):
    """Colunas da planilha (pelo nome do cabeçalho)."""

    date: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=80)
    amount: str | None = Field(default=None, max_length=80)
    debit: str | None = Field(default=None, max_length=80)
    credit: str | None = Field(default=None, max_length=80)
    identifier: str | None = Field(default=None, max_length=80)
    date_format: Literal["dmy", "ymd"] = "dmy"
    invert: bool = False
    # A planilha da própria pessoa.
    category: str | None = Field(default=None, max_length=80)
    subcategory: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, max_length=80)
    installment: str | None = Field(default=None, max_length=80)
    installments: str | None = Field(default=None, max_length=80)

    def to_mapping(self) -> TableMapping:
        return TableMapping(**self.model_dump())


class PreviewOut(BaseModel):
    rows: list[PreviewRowOut]
    errors: list[LineErrorOut]
    already_imported: bool
    other_account_id: uuid.UUID | None
    account_mismatch: bool
    currency_mismatch: bool
    bank_balance: str | None
    bank_balance_date: date | None
    kind_mismatch: bool = False
    origin: Literal["ofx", "table"] = "ofx"
    # Planilha: as colunas usadas; sem elas, o cabeçalho e algumas linhas para escolher.
    mapping: MappingIn | None = None
    needs_mapping: bool = False
    headers: list[str] = []
    sample: list[list[str]] = []
    new_categories: list[str] = []


def _mapping(raw: str | None) -> TableMapping | None:
    """O campo `mapping` do formulário (JSON) ou nada."""
    if not raw:
        return None
    try:
        return MappingIn.model_validate_json(raw).to_mapping()
    except ValidationError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Colunas da planilha inválidas."
        ) from None


class ImportOut(BaseModel):
    import_id: uuid.UUID | None
    read: int
    inserted: int
    duplicates: int
    categorized: int
    already_imported: bool
    errors: list[LineErrorOut]
    recurring_skipped: int = 0  # linhas que um recorrente já lançou e ficaram de fora
    automatic: int = 0  # com a categoria que a pessoa sempre usa ali
    completed: int = 0  # já estavam no app e ganharam o que a planilha trazia


class ImportSummaryOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    file_name: str
    rows_read: int
    rows_inserted: int
    created_at: datetime


def _read(file: UploadFile) -> bytes:
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Arquivo maior que 2 MB.")
    return content


def _preview_out(result: import_cases.ImportPreview) -> PreviewOut:
    return PreviewOut(
        rows=[
            PreviewRowOut(
                posted_on=r.posted_on,
                amount=f"{r.amount:.2f}",
                description=r.description,
                category_id=r.category_id,
                duplicate=r.duplicate,
                transfer=r.transfer,
                recurring=None
                if r.recurring is None
                else RecurringMatchOut(
                    description=r.recurring.description,
                    posted_on=r.recurring.posted_on,
                    amount=str(r.recurring.amount),
                ),
                automatic=r.automatic,
                category_name=r.category_name,
            )
            for r in result.rows
        ],
        errors=[LineErrorOut(line=e.line, message=e.message) for e in result.errors],
        already_imported=result.already_imported,
        other_account_id=result.other_account_id,
        account_mismatch=result.account_mismatch,
        currency_mismatch=result.currency_mismatch,
        bank_balance=f"{result.bank_balance:.2f}" if result.bank_balance is not None else None,
        bank_balance_date=result.bank_balance_date,
        kind_mismatch=result.kind_mismatch,
        origin="table" if result.origin == "table" else "ofx",
        mapping=MappingIn(**asdict(result.mapping)) if result.mapping else None,
        headers=result.headers,
        sample=result.sample,
        new_categories=result.new_categories,
    )


def _needs_mapping(headers: list[str], sample: list[list[str]]) -> PreviewOut:
    """Planilha ainda sem colunas: a tela mostra o cabeçalho para a pessoa escolher."""
    return PreviewOut(
        rows=[],
        errors=[],
        already_imported=False,
        other_account_id=None,
        account_mismatch=False,
        currency_mismatch=False,
        bank_balance=None,
        bank_balance_date=None,
        needs_mapping=True,
        headers=headers,
        sample=sample,
    )


@router.post("/imports/preview")
def preview_import(
    fin: Fin,
    gate: Gate,
    account_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
    mapping: Annotated[str | None, Form(max_length=2000)] = None,
) -> PreviewOut:
    content = _read(file)
    chosen = _mapping(mapping)
    with finance_slot(gate, fin.user_id), finance_errors():
        try:
            result = import_cases.preview(fin, account_id, content, chosen)
        except import_cases.MappingNeededError as needed:
            return _needs_mapping(needed.headers, needed.sample)
    return _preview_out(result)


def _import_out(result: import_cases.ImportResult) -> ImportOut:
    return ImportOut(
        import_id=result.import_id,
        read=result.read,
        inserted=result.inserted,
        duplicates=result.duplicates,
        categorized=result.categorized,
        already_imported=result.already_imported,
        errors=[LineErrorOut(line=e.line, message=e.message) for e in result.errors],
        recurring_skipped=result.recurring_skipped,
        automatic=result.automatic,
        completed=result.completed,
    )


@router.post("/imports", status_code=status.HTTP_201_CREATED)
def import_statement(
    *,
    fin: Fin,
    account_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
    mapping: Annotated[str | None, Form(max_length=2000)] = None,
    skip_recurring: Annotated[bool, Form()] = True,
    create_categories: Annotated[bool, Form()] = False,
) -> ImportOut:
    """`skip_recurring`: a linha que um recorrente já lançou fica de fora (a prévia avisa);
    `false` importa tudo. `create_categories`: cria as que a planilha traz e a pessoa não tem."""
    content = _read(file)
    chosen = _mapping(mapping)
    with finance_errors():
        result = import_cases.import_statement(
            fin,
            account_id,
            file.filename or "",
            content,
            chosen,
            skip_recurring=skip_recurring,
            create_categories=create_categories,
        )
    return _import_out(result)


class BatchPreviewOut(BaseModel):
    account_id: uuid.UUID
    detected: bool  # a conta veio do número que está no arquivo
    needs_mapping: bool
    error: str | None
    preview: PreviewOut | None


class BatchImportedOut(BaseModel):
    account_id: uuid.UUID
    error: str | None
    result: ImportOut | None


def _batch(files: list[UploadFile], accounts: str) -> list[import_cases.BatchFile]:
    """Os arquivos do lote com a conta escolhida de cada um (`accounts`: ids separados
    por vírgula na ordem dos arquivos; vazio = descobrir). O lote inteiro cabe no limite
    de um arquivo: o corpo aceito pelo servidor não muda."""
    if not 1 <= len(files) <= import_cases.MAX_BATCH_FILES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Escolha de 1 a {import_cases.MAX_BATCH_FILES} arquivos.",
        )
    chosen = accounts.split(",") if accounts else []
    found: list[import_cases.BatchFile] = []
    total = 0
    for index, file in enumerate(files):
        content = _read(file)
        total += len(content)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE, "Os arquivos juntos passam de 2 MB."
            )
        raw = chosen[index] if index < len(chosen) else ""
        account_id = finance_id(raw, "Conta não encontrada.") if raw else None
        found.append(import_cases.BatchFile(file.filename or "", content, account_id))
    return found


BatchAccounts = Annotated[str, Form(max_length=800)]


@router.post("/imports/batch/preview")
def preview_batch(
    fin: Fin,
    gate: Gate,
    account_id: Annotated[uuid.UUID, Form()],
    files: Annotated[list[UploadFile], File()],
    accounts: BatchAccounts = "",
) -> list[BatchPreviewOut]:
    """Prévia de vários arquivos numa chamada (um só desconto no limite de importação)."""
    batch = _batch(files, accounts)
    with finance_slot(gate, fin.user_id), finance_errors():
        found = import_cases.preview_batch(fin, account_id, batch)
    return [
        BatchPreviewOut(
            account_id=item.account_id,
            detected=item.detected,
            needs_mapping=item.needs_mapping,
            error=item.error,
            preview=None if item.preview is None else _preview_out(item.preview),
        )
        for item in found
    ]


@router.post("/imports/batch", status_code=status.HTTP_201_CREATED)
def import_batch(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    fin: Fin,
    gate: Gate,
    account_id: Annotated[uuid.UUID, Form()],
    files: Annotated[list[UploadFile], File()],
    accounts: BatchAccounts = "",
    skip_recurring: Annotated[bool, Form()] = True,  # noqa: FBT002 - campo do formulário
) -> list[BatchImportedOut]:
    batch = _batch(files, accounts)
    with finance_slot(gate, fin.user_id), finance_errors():
        done = import_cases.import_batch(fin, account_id, batch, skip_recurring=skip_recurring)
    return [
        BatchImportedOut(
            account_id=item.account_id,
            error=item.error,
            result=None if item.result is None else _import_out(item.result),
        )
        for item in done
    ]


@router.get("/imports")
def list_imports(fin: Fin) -> list[ImportSummaryOut]:
    return [
        ImportSummaryOut(
            id=row.id,
            account_id=row.account_id,
            file_name=row.file_name,
            rows_read=row.rows_read,
            rows_inserted=row.rows_inserted,
            created_at=row.created_at,
        )
        for row in import_cases.list_imports(fin)
    ]


@router.delete("/imports/{import_id}", status_code=status.HTTP_204_NO_CONTENT)
def undo_import(import_id: str, fin: Fin) -> Response:
    with finance_errors():
        import_cases.undo_import(fin, finance_id(import_id, "Importação não encontrada."))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Resumo -------------------------------------------------------------------------


class CategoryTotalOut(BaseModel):
    category_id: uuid.UUID | None
    kind: str
    currency: str
    total: str
    count: int


class MonthFlowOut(BaseModel):
    month: str
    currency: str
    income: str
    expense: str


class CardCreditOut(BaseModel):
    currency: str
    total: str
    count: int


class IncompleteMonthOut(BaseModel):
    month: str
    accounts: list[str]


class SummaryOut(BaseModel):
    month: str
    accounts: list[AccountOut]
    totals: list[CategoryTotalOut]
    transfer_suggestions: int
    # Receitas e gastos dos 6 meses até `month`, por moeda (mês sem movimento zerado).
    trend: list[MonthFlowOut]
    # Saldo de "Para terceiros (a receber)" em todo o histórico, em reais ("0.00" = nada).
    owed: str
    # Os 12 meses fechados antes de `month`, pelas mesmas regras: base do gasto médio.
    closed: list[MonthFlowOut]
    # O que entrou nos cartões sem categoria no mês, fora das somas: estorno ou pagamento da
    # fatura sem ligação (a pessoa diz qual).
    card_credits: list[CardCreditOut]
    # Meses fechados (até `month`) em que pode faltar extrato de alguma conta.
    incomplete: list[IncompleteMonthOut]
    # Lançamentos do mês que ainda não dizem o que são ("Para resolver").
    to_reconcile: int
    # Tudo o que falta receber de alguém em reais (aba A receber), fora `owed`.
    receivable: str


def _incomplete_out(rows: list[summary_cases.IncompleteMonth]) -> list[IncompleteMonthOut]:
    return [IncompleteMonthOut(month=str(r.month), accounts=r.accounts) for r in rows]


def _flow_out(flow: summary_cases.MonthFlow) -> MonthFlowOut:
    return MonthFlowOut(
        month=str(flow.month),
        currency=flow.currency.value,
        income=f"{flow.income:.2f}",
        expense=f"{flow.expense:.2f}",
    )


@router.get("/summary")
def summary(fin: Fin, today: Today, month: Annotated[str, Query(pattern=_MONTH)]) -> SummaryOut:
    with finance_errors():
        result = summary_cases.month_summary(fin, calendar_month(month), today)
        waiting = reconciliation_cases.count_pending(fin, calendar_month(month))
        receivable = total_owed(fin)
    return SummaryOut(
        month=str(result.month),
        accounts=[_account_out(item) for item in result.accounts],
        totals=[
            CategoryTotalOut(
                category_id=t.category_id,
                kind=t.kind.value,
                currency=t.currency.value,
                total=f"{t.total:.2f}",
                count=t.count,
            )
            for t in result.totals
        ],
        transfer_suggestions=result.transfer_suggestions,
        owed=f"{result.owed:.2f}",
        trend=[_flow_out(f) for f in result.trend],
        closed=[_flow_out(f) for f in result.closed],
        card_credits=[
            CardCreditOut(currency=c.currency.value, total=f"{c.total:.2f}", count=c.count)
            for c in result.card_credits
        ],
        incomplete=_incomplete_out(result.incomplete),
        to_reconcile=waiting,
        receivable=f"{receivable:.2f}",
    )


class CategoryMonthsOut(BaseModel):
    category_id: uuid.UUID | None  # nulo = gasto sem categoria
    values: list[str]  # na ordem de `months`
    total: str
    average: str


class SpendingHistoryOut(BaseModel):
    months: list[str]
    rows: list[CategoryMonthsOut]


@router.get("/spending-history")
def spending_history(
    fin: Fin, today: Today, month: Annotated[str, Query(pattern=_MONTH)]
) -> SpendingHistoryOut:
    """Gasto por categoria nos 12 meses até `month`, em reais (somado no banco)."""
    with finance_errors():
        result = summary_cases.spending_history(fin, calendar_month(month), today)
    return SpendingHistoryOut(
        months=[str(m) for m in result.months],
        rows=[
            CategoryMonthsOut(
                category_id=r.category_id,
                values=[f"{v:.2f}" for v in r.values],
                total=f"{r.total:.2f}",
                average=f"{r.average:.2f}",
            )
            for r in result.rows
        ],
    )


class SubcategorySpendingOut(BaseModel):
    category_id: uuid.UUID
    subcategory_id: uuid.UUID
    total: str


@router.get("/subcategory-spending")
def subcategory_spending(
    fin: Fin,
    month: Annotated[str, Query(pattern=_MONTH)],
    since: Annotated[str | None, Query(pattern=_MONTH)] = None,
) -> list[SubcategorySpendingOut]:
    """Gasto por subcategoria no mês, ou de `since` até ele (no máximo 12 meses), em reais."""
    with finance_errors():
        last = calendar_month(month)
        first = last if since is None else calendar_month(since)
        if not 0 <= (last.year - first.year) * 12 + last.month - first.month < 12:  # noqa: PLR2004
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Escolha um período de até 12 meses."
            )
        rows = summary_cases.subcategory_spending(fin, last, first)
    return [
        SubcategorySpendingOut(category_id=c, subcategory_id=s, total=f"{total:.2f}")
        for c, s, total in rows
    ]


class DayFlowOut(BaseModel):
    day: date
    income: str
    expense: str


@router.get("/days")
def month_days(fin: Fin, month: Annotated[str, Query(pattern=_MONTH)]) -> list[DayFlowOut]:
    """Receitas e gastos de cada dia do mês com movimento, em reais (o calendário)."""
    with finance_errors():
        result = summary_cases.month_days(fin, calendar_month(month))
    return [
        DayFlowOut(day=d.day, income=f"{d.income:.2f}", expense=f"{d.expense:.2f}") for d in result
    ]


class LifestyleOut(BaseModel):
    months: int
    first: str
    last: str
    income_before: str
    income_now: str
    expense_before: str
    expense_now: str
    verdict: Lifestyle


class CategoryChangeOut(BaseModel):
    kind: CategoryKind
    category_id: uuid.UUID | None
    now: str
    before: str


class ComparisonOut(BaseModel):
    start: date
    end: date
    before_start: date
    before_end: date
    rows: list[CategoryChangeOut]


class RhythmOut(BaseModel):
    months: int
    weekdays: list[str]
    days: list[str]


class TrendsOut(BaseModel):
    lifestyle: LifestyleOut | None
    month: ComparisonOut
    year: ComparisonOut
    rhythm: RhythmOut | None


def _comparison_out(result: Comparison) -> ComparisonOut:
    return ComparisonOut(
        start=result.now.start,
        end=result.now.end,
        before_start=result.before.start,
        before_end=result.before.end,
        rows=[
            CategoryChangeOut(
                kind=r.kind, category_id=r.category_id, now=f"{r.now:.2f}", before=f"{r.before:.2f}"
            )
            for r in result.rows
        ],
    )


@router.get("/trends")
def trends(fin: Fin, today: Today, month: Annotated[str, Query(pattern=_MONTH)]) -> TrendsOut:
    """Renda contra gasto, ano contra ano e ritmo dos gastos, em reais (somado no banco)."""
    with finance_errors():
        result = summary_cases.trends(fin, calendar_month(month), today)
    life, pace = result.lifestyle, result.rhythm
    return TrendsOut(
        lifestyle=life
        and LifestyleOut(
            months=life.months,
            first=str(life.first),
            last=str(life.last),
            income_before=f"{life.income_before:.2f}",
            income_now=f"{life.income_now:.2f}",
            expense_before=f"{life.expense_before:.2f}",
            expense_now=f"{life.expense_now:.2f}",
            verdict=life.verdict,
        ),
        month=_comparison_out(result.month),
        year=_comparison_out(result.year),
        rhythm=pace
        and RhythmOut(
            months=pace.months,
            weekdays=[f"{v:.2f}" for v in pace.weekdays],
            days=[f"{v:.2f}" for v in pace.days],
        ),
    )


# --- Orçamento (F3) -----------------------------------------------------------------


class BudgetIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    # AAAA-MM: só aquele mês (exceção); sem mês, o padrão de todo mês.
    month: str | None = Field(default=None, pattern=_MONTH)
    # A sobra passa para o mês seguinte (só no padrão; nulo = como estava).
    carry: bool | None = None


class BudgetLineOut(BaseModel):
    category_id: uuid.UUID
    budget: str | None
    spent: str
    remaining: str | None
    pct_used: str | None
    status: Literal["ok", "warn", "over", "none"]
    # O orçamento do mês é a exceção (não o padrão).
    month_only: bool
    # A sobra dos meses anteriores, já contada em `remaining`, `pct_used` e `status`.
    carried: str
    # A sobra desta categoria passa para o mês seguinte.
    carries: bool


class MonthBudgetOut(BaseModel):
    month: str
    lines: list[BudgetLineOut]
    total_budget: str
    total_spent: str


def _month(raw: str | None) -> YearMonth | None:
    return None if raw is None else calendar_month(raw)


@router.get("/budgets")
def month_budget(
    fin: Fin, today: Today, month: Annotated[str, Query(pattern=_MONTH)]
) -> MonthBudgetOut:
    """Orçado, gasto, quanto falta e situação de cada categoria no mês (em reais)."""
    with finance_errors():
        result = budget_cases.month_budget(fin, calendar_month(month), today)
    return MonthBudgetOut(
        month=str(result.month),
        lines=[
            BudgetLineOut(
                category_id=line.category_id,
                budget=None if line.budget is None else f"{line.budget:.2f}",
                spent=f"{line.spent:.2f}",
                remaining=None if line.remaining is None else f"{line.remaining:.2f}",
                pct_used=None if line.pct_used is None else f"{line.pct_used:.1f}",
                status=line.status.value,
                month_only=line.category_id in result.overridden,
                carried=f"{line.carried:.2f}",
                carries=line.category_id in result.carrying,
            )
            for line in result.lines
        ],
        total_budget=f"{result.total_budget:.2f}",
        total_spent=f"{result.total_spent:.2f}",
    )


@router.put("/budgets/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def set_budget(category_id: str, body: BudgetIn, fin: Fin, today: Today) -> Response:
    with finance_errors():
        budget_cases.set_budget(
            fin,
            finance_id(category_id, "Categoria não encontrada."),
            body.amount,
            _month(body.month),
            today=today,
            carry=body.carry,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/budgets/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(
    category_id: str,
    fin: Fin,
    month: Annotated[str | None, Query(pattern=_MONTH)] = None,
) -> Response:
    with finance_errors():
        budget_cases.delete_budget(
            fin, finance_id(category_id, "Orçamento não encontrado."), _month(month)
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Grupos do orçamento por % da receita (estilo AUVP) ----------------------------


class BudgetGroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=group_cases.MAX_NAME)
    percent: Decimal = Field(gt=0, le=100, max_digits=5, decimal_places=2)
    category_ids: list[uuid.UUID] = Field(
        default_factory=list, max_length=group_cases.MAX_CATEGORIES_PER_GROUP
    )


class BudgetGroupLineOut(BaseModel):
    id: uuid.UUID
    name: str
    percent: str
    category_ids: list[uuid.UUID]
    target: str | None  # None = sem receita no mês
    spent: str
    remaining: str | None
    pct_used: str | None
    status: Literal["ok", "warn", "over", "none"]


class MonthGroupsOut(BaseModel):
    month: str
    income: str
    allocated: str  # soma das % (pode passar de 100)
    ungrouped: str  # gasto das categorias fora dos grupos
    groups: list[BudgetGroupLineOut]


def _group_in(body: BudgetGroupIn) -> group_cases.GroupInput:
    return group_cases.GroupInput(body.name, body.percent, body.category_ids)


@router.get("/budget-groups")
def month_groups(fin: Fin, month: Annotated[str, Query(pattern=_MONTH)]) -> MonthGroupsOut:
    """Meta (% da receita do mês) e gasto de cada grupo, em reais."""
    with finance_errors():
        result = group_cases.month_groups(fin, calendar_month(month))
    report = result.report
    return MonthGroupsOut(
        month=str(result.month),
        income=f"{report.income:.2f}",
        allocated=f"{report.allocated:.2f}",
        ungrouped=f"{report.ungrouped:.2f}",
        groups=[
            BudgetGroupLineOut(
                id=line.group.id,
                name=line.group.name,
                percent=f"{line.group.percent:.2f}",
                category_ids=sorted(
                    (c for c, g in result.members.items() if g == line.group.id), key=str
                ),
                target=None if line.target is None else f"{line.target:.2f}",
                spent=f"{line.spent:.2f}",
                remaining=None if line.remaining is None else f"{line.remaining:.2f}",
                pct_used=None if line.pct_used is None else f"{line.pct_used:.1f}",
                status=line.status.value,
            )
            for line in report.lines
        ],
    )


@router.post("/budget-groups", status_code=status.HTTP_201_CREATED)
def create_group(body: BudgetGroupIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=group_cases.create_group(fin, _group_in(body)))


@router.put("/budget-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_group(group_id: str, body: BudgetGroupIn, fin: Fin) -> Response:
    with finance_errors():
        group_cases.update_group(
            fin, finance_id(group_id, "Grupo não encontrado."), _group_in(body)
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/budget-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(group_id: str, fin: Fin) -> Response:
    with finance_errors():
        group_cases.delete_group(fin, finance_id(group_id, "Grupo não encontrado."))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Previsão (F3b) -----------------------------------------------------------------


class ForecastIn(BaseModel):
    name: str = Field(min_length=1, max_length=forecast_cases.MAX_NAME)
    category_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    start: str = Field(pattern=_MONTH)
    # Nulo = só uma vez no mês `start`.
    every_months: int | None = Field(default=None, ge=1, le=60)
    end: str | None = Field(default=None, pattern=_MONTH)


class ForecastOut(BaseModel):
    id: uuid.UUID
    name: str
    category_id: uuid.UUID
    amount: str
    start: str
    every_months: int | None
    end: str | None
    # O próximo mês (a partir deste) em que acontece; nulo se já acabou.
    next: str | None


class ProjectionCategoryOut(BaseModel):
    category_id: uuid.UUID | None  # nulo = parcela ou recorrente sem categoria
    forecast: str
    installments: str
    recurring: str


class ProjectionMonthOut(BaseModel):
    month: str
    forecast: str
    installments: str
    # Gastos recorrentes do mês (em reais, contas ativas, sem os pulados).
    recurring: str
    budget: str
    # O previsto, recorrentes e parcelas só das categorias com orçamento no mês: é o que se
    # compara com `budget` (o orçamento não cobre as outras categorias).
    budgeted: str
    categories: list[ProjectionCategoryOut]


class OccurrenceOut(BaseModel):
    forecast_id: uuid.UUID
    name: str
    category_id: uuid.UUID
    amount: str
    # O gasto do mês que realizou a previsão; nulo = em aberto.
    realized: str | None
    # O recorrente do mês que cobre a previsão (ela não conta naquele mês); nulo = nenhum.
    covered_by: str | None = None


class BalanceProjectionOut(BaseModel):
    start: str
    income: str
    expense: str
    months_used: int
    # No mês em curso só entra o que falta: o que já entrou e saiu está em `start`.
    income_left: str
    expense_left: str
    # Saldo no fim de cada um dos 12 meses (na ordem de `months`).
    balances: list[str]
    # Meses da média em que pode faltar extrato de alguma conta.
    incomplete: list[IncompleteMonthOut]


class ProjectionOut(BaseModel):
    month: str
    months: list[ProjectionMonthOut]
    occurrences: list[OccurrenceOut]
    # Só quando `month` é o mês de hoje e houve movimento nos últimos 12 meses.
    balance: BalanceProjectionOut | None = None


def _forecast_input(body: ForecastIn) -> forecast_cases.ForecastInput:
    return forecast_cases.ForecastInput(
        name=body.name,
        category_id=body.category_id,
        amount=body.amount,
        start=calendar_month(body.start),
        every=body.every_months,
        end=_month(body.end),
    )


def _forecast_out(view: forecast_cases.ForecastView, today: date) -> ForecastOut:
    upcoming = forecast_cases.next_occurrence(view, today)
    return ForecastOut(
        id=view.id,
        name=view.name,
        category_id=view.category_id,
        amount=f"{view.amount:.2f}",
        start=str(view.start),
        every_months=view.every,
        end=None if view.end is None else str(view.end),
        next=None if upcoming is None else str(upcoming),
    )


@router.get("/forecasts")
def list_forecasts(fin: Fin, today: Today) -> list[ForecastOut]:
    with finance_errors():
        return [_forecast_out(item, today) for item in forecast_cases.list_forecasts(fin)]


@router.post("/forecasts", status_code=status.HTTP_201_CREATED)
def create_forecast(body: ForecastIn, fin: Fin, today: Today) -> ForecastOut:
    with finance_errors():
        return _forecast_out(forecast_cases.create_forecast(fin, _forecast_input(body)), today)


@router.put("/forecasts/{forecast_id}")
def update_forecast(forecast_id: str, body: ForecastIn, fin: Fin, today: Today) -> ForecastOut:
    with finance_errors():
        view = forecast_cases.update_forecast(
            fin, finance_id(forecast_id, "Previsão não encontrada."), _forecast_input(body)
        )
        return _forecast_out(view, today)


@router.delete("/forecasts/{forecast_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_forecast(forecast_id: str, fin: Fin) -> Response:
    with finance_errors():
        forecast_cases.delete_forecast(fin, finance_id(forecast_id, "Previsão não encontrada."))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/forecast")
def forecast_projection(
    fin: Fin, gate: Gate, today: Today, month: Annotated[str, Query(pattern=_MONTH)]
) -> ProjectionOut:
    """Os 12 meses a partir de `month`: previsto, recorrentes, parcelas dos cartões e
    orçamento, por mês e categoria, e as previsões do mês com o que já se realizou ou o
    recorrente que as cobre (em reais)."""
    with finance_slot(gate, fin.user_id), finance_errors():
        result = forecast_cases.projection(fin, calendar_month(month), today)
    return ProjectionOut(
        month=str(result.month),
        months=[
            ProjectionMonthOut(
                month=str(m.month),
                forecast=f"{m.forecast:.2f}",
                installments=f"{m.installments:.2f}",
                recurring=f"{m.recurring:.2f}",
                budget=f"{result.budgets[m.month]:.2f}",
                budgeted=f"{result.budgeted[m.month]:.2f}",
                categories=[
                    ProjectionCategoryOut(
                        category_id=category_id,
                        forecast=f"{forecast:.2f}",
                        installments=f"{installments:.2f}",
                        recurring=f"{recurring:.2f}",
                    )
                    for category_id, (forecast, installments, recurring) in m.by_category.items()
                ],
            )
            for m in result.months
        ],
        occurrences=[
            OccurrenceOut(
                forecast_id=o.forecast_id,
                name=o.name,
                category_id=o.category_id,
                amount=f"{o.amount:.2f}",
                realized=None if o.realized is None else f"{o.realized:.2f}",
                covered_by=o.covered_by,
            )
            for o in result.occurrences
        ],
        balance=None
        if result.balance is None
        else BalanceProjectionOut(
            start=f"{result.balance.start:.2f}",
            income=f"{result.balance.income:.2f}",
            expense=f"{result.balance.expense:.2f}",
            months_used=result.balance.months_used,
            income_left=f"{result.balance.left.income:.2f}",
            expense_left=f"{result.balance.left.expense:.2f}",
            balances=[f"{b:.2f}" for b in result.balance.balances],
            incomplete=_incomplete_out(result.balance.incomplete),
        ),
    )


# --- Sugestões pelo histórico --------------------------------------------------------


class RecurringOut(BaseModel):
    pattern: str
    category_id: uuid.UUID | None
    amount: str
    every_months: int
    last: str
    next: str
    count: int
    # Para virar recorrente: o dia que costuma cair e a conta da cobrança mais recente
    # (`None` quando ela está arquivada).
    day: int
    account_id: uuid.UUID | None


class RuleSuggestionOut(BaseModel):
    pattern: str
    category_id: uuid.UUID | None
    count: int


class PriceRiseOut(BaseModel):
    pattern: str
    category_id: uuid.UUID | None
    usual: str
    amount: str
    every_months: int
    month: str


class RepeatedChargeOut(BaseModel):
    pattern: str
    category_id: uuid.UUID | None
    amount: str
    count: int
    month: str
    days: list[int]
    refunded: int


class FeeOut(BaseModel):
    name: str
    amount: str


class YearFeesOut(BaseModel):
    year: int
    fees: str
    iof: str
    interest: str
    count: int
    top: list[FeeOut]


class SuggestionsOut(BaseModel):
    recurring: list[RecurringOut]
    rules: list[RuleSuggestionOut]
    price_rises: list[PriceRiseOut]
    repeated: list[RepeatedChargeOut]
    fees: YearFeesOut


SuggestionsGate = Annotated[ReportGate, Depends(get_finance_suggestions_gate)]


@router.get("/suggestions")
def suggestions(fin: Fin, gate: SuggestionsGate, today: Today) -> SuggestionsOut:
    """Gastos que voltam (para virar previsão ou recorrente) e textos repetidos sem regra
    (para virar regra), pelo histórico, e as cobranças para conferir: mais caras, repetidas e
    as tarifas e o IOF do ano. Só leitura; decifra até 25 meses: uma por pessoa de cada vez
    e poucas no processo (trava própria, para abrir junto com a projeção)."""
    with finance_slot(gate, fin.user_id), finance_errors():
        result = suggestion_cases.suggestions(fin, today)
    return SuggestionsOut(
        recurring=[
            RecurringOut(
                pattern=r.pattern,
                category_id=r.category_id,
                amount=f"{r.amount:.2f}",
                every_months=r.every,
                last=str(r.last),
                next=str(r.next),
                count=r.count,
                day=r.day,
                account_id=r.account_id,
            )
            for r in result.recurring
        ],
        rules=[
            RuleSuggestionOut(pattern=s.pattern, category_id=s.category_id, count=s.count)
            for s in result.rules
        ],
        price_rises=[
            PriceRiseOut(
                pattern=r.pattern,
                category_id=r.category_id,
                usual=f"{r.usual:.2f}",
                amount=f"{r.amount:.2f}",
                every_months=r.every,
                month=str(r.month),
            )
            for r in result.price_rises
        ],
        repeated=[
            RepeatedChargeOut(
                pattern=r.pattern,
                category_id=r.category_id,
                amount=f"{r.amount:.2f}",
                count=r.count,
                month=str(r.month),
                days=r.days,
                refunded=r.refunded,
            )
            for r in result.repeated
        ],
        fees=YearFeesOut(
            year=result.fees.year,
            fees=f"{result.fees.fees:.2f}",
            iof=f"{result.fees.iof:.2f}",
            interest=f"{result.fees.interest:.2f}",
            count=result.fees.count,
            top=[FeeOut(name=n, amount=f"{a:.2f}") for n, a in result.fees.top],
        ),
    )


# --- Cartões (F2) -------------------------------------------------------------------


class InvoiceEntryOut(BaseModel):
    posted_on: date
    amount: str
    description: str
    number: int
    total: int


class CardLimitOut(BaseModel):
    limit: str
    used: str
    available: str
    pct_used: str
    status: Literal["ok", "warn", "over"]


class InvoiceHintOut(BaseModel):
    kind: Literal["installment", "neighbor", "repeated", "extra"]
    description: str
    amount: str
    transaction_id: uuid.UUID | None


class InvoiceCheckOut(BaseModel):
    bank_total: str
    difference: str  # banco menos app; "0.00": bate
    hints: list[InvoiceHintOut]


class InvoiceCheckIn(BaseModel):
    # O total que o banco mostra; nulo apaga a conferência. Negativo: fatura com crédito.
    total: Amount | None


class InvoiceOut(BaseModel):
    card_id: uuid.UUID
    month: str
    closing: date
    due: date
    previous_closing: date
    currency: str
    total: str
    paid: str
    status: Literal["open", "closed", "paid", "overdue"]
    entries: list[TransactionOut]
    projected: list[InvoiceEntryOut]
    # Pagamentos do extrato ainda não ligados ao cartão (confirmar em transferências).
    pending_transfers: int
    # Limite comprometido hoje (dívida + parcelas que vêm); nulo sem limite cadastrado.
    limit: CardLimitOut | None = None
    check: InvoiceCheckOut | None = None


class PaymentIn(BaseModel):
    from_account_id: uuid.UUID
    amount: Amount = Field(gt=0)
    posted_on: date


@router.get("/cards/{card_id}/invoice")
def card_invoice(
    card_id: str,
    fin: Fin,
    gate: Gate,
    today: Today,
    month: Annotated[str, Query(pattern=_MONTH)],
) -> InvoiceOut:
    """A fatura do cartão que vence no mês (compras, estornos, pago e parcelas previstas)."""
    with finance_slot(gate, fin.user_id), finance_errors():
        period = YearMonth.parse(month)
        result = card_cases.invoice(
            fin, finance_id(card_id, "Cartão não encontrado."), period.year, period.month, today
        )
    return InvoiceOut(
        card_id=result.card_id,
        month=month,
        closing=result.closing,
        due=result.due,
        previous_closing=result.previous_closing,
        currency=result.currency.value,
        total=f"{result.total:.2f}",
        paid=f"{result.paid:.2f}",
        status=result.status,
        entries=[transaction_out(item) for item in result.entries],
        projected=[
            InvoiceEntryOut(
                posted_on=item.posted_on,
                amount=f"{item.amount:.2f}",
                description=item.text,
                number=item.number,
                total=item.total,
            )
            for item in result.projected
        ],
        pending_transfers=result.pending_transfers,
        limit=None
        if result.limit is None
        else CardLimitOut(
            limit=f"{result.limit.limit:.2f}",
            used=f"{result.limit.used:.2f}",
            available=f"{result.limit.available:.2f}",
            pct_used=f"{result.limit.pct_used:.1f}",
            status=result.limit.status.value,
        ),
        check=None
        if result.check is None
        else InvoiceCheckOut(
            bank_total=f"{result.check.bank_total:.2f}",
            difference=f"{result.check.difference:.2f}",
            hints=[
                InvoiceHintOut(
                    kind=hint.kind,
                    description=hint.text,
                    amount=f"{hint.amount:.2f}",
                    transaction_id=hint.id,
                )
                for hint in result.check.hints
            ],
        ),
    )


@router.put("/cards/{card_id}/invoice/check", status_code=status.HTTP_204_NO_CONTENT)
def check_card_invoice(
    card_id: str, body: InvoiceCheckIn, fin: Fin, month: Annotated[str, Query(pattern=_MONTH)]
) -> Response:
    """Quanto o banco mostra nesta fatura, para comparar com a soma do app."""
    with finance_errors():
        card_cases.check_invoice(
            fin,
            finance_id(card_id, "Cartão não encontrado."),
            YearMonth.parse(month),
            body.total,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/cards/{card_id}/payments", status_code=status.HTTP_201_CREATED)
def pay_invoice(card_id: str, body: PaymentIn, fin: Fin) -> CreatedOut:
    """Pagamento da fatura: saída na conta e entrada no cartão, já como transferência."""
    with finance_errors():
        group = card_cases.pay_invoice(
            fin,
            finance_id(card_id, "Cartão não encontrado."),
            from_account_id=body.from_account_id,
            amount=body.amount,
            posted_on=body.posted_on,
        )
    return CreatedOut(id=group)
