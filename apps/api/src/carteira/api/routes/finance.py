"""Finanças (ADR 0014): contas, categorias, lançamentos, regras, transferências, OFX e
resumo do mês. Sempre da pessoa da sessão (não da carteira de investimentos); recurso de
outra pessoa = 404. Anti-CSRF (`require_web_client`) no roteador inteiro, GET incluído.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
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
from pydantic import BaseModel, Field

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
from carteira.api.routes.portfolio import MAX_UPLOAD_BYTES
from carteira.application.finance import accounts as account_cases
from carteira.application.finance import imports as import_cases
from carteira.application.finance import summary as summary_cases
from carteira.application.finance import transactions as tx_cases
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.core.config import Settings
from carteira.core.crypto import DecryptionError, master_key_ready
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.finance.accounts import AccountKind, Institution
from carteira.domain.finance.categories import CategoryKind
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
    return Finance(FinanceRepository(db), user_repo, audit_repo, key, user_id)


Fin = Annotated[Finance, Depends(finance)]


@contextmanager
def _errors() -> Iterator[None]:
    """Erros de domínio viram 404, 409 ou 422 sem dado nenhum além da mensagem."""
    try:
        yield
    except FinanceNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except FinanceConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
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


def _id(raw: str, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} não encontrada.") from None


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
    )


@router.get("/accounts")
def list_accounts(fin: Fin) -> list[AccountOut]:
    with _errors():
        return [_account_out(item) for item in account_cases.list_accounts(fin)]


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
def create_account(body: AccountIn, fin: Fin) -> CreatedOut:
    with _errors():
        return CreatedOut(id=account_cases.create_account(fin, body.to_input()))


@router.put("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_account(account_id: str, body: AccountIn, fin: Fin) -> Response:
    with _errors():
        account_cases.update_account(
            fin, _id(account_id, "Conta"), body.to_input(), archived=body.archived
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: str, fin: Fin, body: DeleteAccountIn | None = None) -> Response:
    with _errors():
        account_cases.delete_account(
            fin, _id(account_id, "Conta"), body.confirmation if body else None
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


@router.get("/categories")
def list_categories(fin: Fin) -> list[CategoryOut]:
    with _errors():
        return [
            CategoryOut(id=c.id, kind=c.kind.value, name=c.name, fallback=c.fallback)
            for c in account_cases.list_categories(fin)
        ]


@router.post("/categories", status_code=status.HTTP_201_CREATED)
def create_category(body: CategoryIn, fin: Fin) -> CreatedOut:
    with _errors():
        return CreatedOut(id=account_cases.create_category(fin, body.kind, body.name))


@router.patch("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def rename_category(category_id: str, body: CategoryNameIn, fin: Fin) -> Response:
    with _errors():
        account_cases.rename_category(fin, _id(category_id, "Categoria"), body.name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: str, fin: Fin) -> Response:
    with _errors():
        account_cases.delete_category(fin, _id(category_id, "Categoria"))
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


class CategorizeOut(BaseModel):
    rule_id: uuid.UUID | None
    recategorized: int


class TransactionOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    posted_on: date
    amount: str
    currency: str
    description: str
    note: str | None
    category_id: uuid.UUID | None
    category_source: str | None
    origin: str
    import_id: uuid.UUID | None
    transfer_id: uuid.UUID | None


def _tx_out(item: tx_cases.TransactionView) -> TransactionOut:
    return TransactionOut(
        id=item.id,
        account_id=item.account_id,
        posted_on=item.posted_on,
        amount=money_out(item.amount),
        currency=item.amount.currency.value,
        description=item.description,
        note=item.note,
        category_id=item.category_id,
        category_source=item.category_source,
        origin=item.origin,
        import_id=item.import_id,
        transfer_id=item.transfer_id,
    )


@router.get("/transactions")
def list_transactions(
    *,
    fin: Fin,
    month: Annotated[str, Query(pattern=_MONTH)],
    account_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    uncategorized: bool = False,
) -> list[TransactionOut]:
    """Os lançamentos de um mês. A busca por texto é feita no navegador: o texto
    procurado (às vezes um nome) não vai na URL nem no log de acesso."""
    with _errors():
        # Sempre um mês (a busca decifra só o período, nunca o histórico inteiro).
        period = YearMonth.parse(month)
        items = tx_cases.list_transactions(
            fin,
            start=period.first_day(),
            end=period.last_day(),
            account_id=account_id,
            category_id=category_id,
            uncategorized=uncategorized,
        )
        return [_tx_out(item) for item in items]


@router.post("/transactions", status_code=status.HTTP_201_CREATED)
def create_transaction(body: TransactionIn, fin: Fin) -> CreatedOut:
    with _errors():
        return CreatedOut(id=tx_cases.create_transaction(fin, body.to_input()))


@router.put("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_transaction(transaction_id: str, body: TransactionIn, fin: Fin) -> Response:
    with _errors():
        tx_cases.update_transaction(fin, _id(transaction_id, "Lançamento"), body.to_input())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def categorize(transaction_id: str, body: CategorizeIn, fin: Fin) -> Response:
    with _errors():
        tx_cases.categorize(
            fin,
            _id(transaction_id, "Lançamento"),
            body.category_id,
            note=body.note,
            keep_note=not body.change_note,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(transaction_id: str, fin: Fin) -> Response:
    with _errors():
        tx_cases.delete_transaction(fin, _id(transaction_id, "Lançamento"))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Regras -------------------------------------------------------------------------


class RuleOut(BaseModel):
    id: uuid.UUID
    pattern: str
    category_id: uuid.UUID
    account_id: uuid.UUID | None
    min_amount: str | None
    max_amount: str | None


class RecategorizedOut(BaseModel):
    recategorized: int


@router.get("/rules")
def list_rules(fin: Fin) -> list[RuleOut]:
    with _errors():
        return [
            RuleOut(
                id=r.id,
                pattern=r.pattern,
                category_id=r.category_id,
                account_id=r.account_id,
                min_amount=str(r.min_amount) if r.min_amount is not None else None,
                max_amount=str(r.max_amount) if r.max_amount is not None else None,
            )
            for r in tx_cases.list_rules(fin)
        ]


@router.post("/rules", status_code=status.HTTP_201_CREATED)
def rule_from(body: RuleFromIn, fin: Fin) -> CategorizeOut:
    """ "Aplicar a parecidos" (limite de alterações pesadas: percorre os lançamentos)."""
    with _errors():
        result = tx_cases.rule_from(fin, body.transaction_id, body.category_id, body.pattern)
    return CategorizeOut(rule_id=result.rule_id, recategorized=result.recategorized)


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: str, fin: Fin) -> RecategorizedOut:
    with _errors():
        return RecategorizedOut(recategorized=tx_cases.delete_rule(fin, _id(rule_id, "Regra")))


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
    with _errors():
        return [
            TransferSuggestionOut(outgoing=_tx_out(s.outgoing), incoming=_tx_out(s.incoming))
            for s in tx_cases.transfer_suggestions(
                fin, start=today - timedelta(days=_SUGGESTION_DAYS), end=today
            )
        ]


@router.post("/transfers", status_code=status.HTTP_201_CREATED)
def link_transfer(body: TransferIn, fin: Fin) -> CreatedOut:
    with _errors():
        return CreatedOut(id=tx_cases.link_transfer(fin, body.outgoing, body.incoming))


@router.delete("/transfers/{group}", status_code=status.HTTP_204_NO_CONTENT)
def unlink_transfer(group: str, fin: Fin) -> Response:
    with _errors():
        tx_cases.unlink_transfer(fin, _id(group, "Transferência"))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Importação OFX -----------------------------------------------------------------


class LineErrorOut(BaseModel):
    line: int
    message: str


class PreviewRowOut(BaseModel):
    posted_on: date
    amount: str
    description: str
    category_id: uuid.UUID | None
    duplicate: bool


class PreviewOut(BaseModel):
    rows: list[PreviewRowOut]
    errors: list[LineErrorOut]
    already_imported: bool
    other_account_id: uuid.UUID | None
    account_mismatch: bool
    currency_mismatch: bool
    bank_balance: str | None
    bank_balance_date: date | None


class ImportOut(BaseModel):
    import_id: uuid.UUID | None
    read: int
    inserted: int
    duplicates: int
    categorized: int
    already_imported: bool
    errors: list[LineErrorOut]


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


@router.post("/imports/preview")
def preview_import(
    fin: Fin, account_id: Annotated[uuid.UUID, Form()], file: Annotated[UploadFile, File()]
) -> PreviewOut:
    content = _read(file)
    with _errors():
        result = import_cases.preview(fin, account_id, content)
    return PreviewOut(
        rows=[
            PreviewRowOut(
                posted_on=r.posted_on,
                amount=f"{r.amount:.2f}",
                description=r.description,
                category_id=r.category_id,
                duplicate=r.duplicate,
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
    )


@router.post("/imports", status_code=status.HTTP_201_CREATED)
def import_statement(
    fin: Fin, account_id: Annotated[uuid.UUID, Form()], file: Annotated[UploadFile, File()]
) -> ImportOut:
    content = _read(file)
    with _errors():
        result = import_cases.import_statement(fin, account_id, file.filename or "", content)
    return ImportOut(
        import_id=result.import_id,
        read=result.read,
        inserted=result.inserted,
        duplicates=result.duplicates,
        categorized=result.categorized,
        already_imported=result.already_imported,
        errors=[LineErrorOut(line=e.line, message=e.message) for e in result.errors],
    )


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
    with _errors():
        import_cases.undo_import(fin, _id(import_id, "Importação"))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Resumo -------------------------------------------------------------------------


class CategoryTotalOut(BaseModel):
    category_id: uuid.UUID | None
    kind: str
    currency: str
    total: str
    count: int


class SummaryOut(BaseModel):
    month: str
    accounts: list[AccountOut]
    totals: list[CategoryTotalOut]
    transfer_suggestions: int


@router.get("/summary")
def summary(fin: Fin, month: Annotated[str, Query(pattern=_MONTH)]) -> SummaryOut:
    with _errors():
        result = summary_cases.month_summary(fin, YearMonth.parse(month))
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
    )
