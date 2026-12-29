"""O que falta resolver em Lançamentos, sempre da pessoa da sessão.

- `GET /finance/reconciliation`: a renda por origem, todas as transações do mês (de qualquer
  conta ou cartão), as que faltam resolver (também nos outros meses), as sugestões de reembolso e
  os já ligados.
- `GET /finance/reconciliation/{id}/matches`: o outro lado de um reembolso, de qualquer período.
- `POST /finance/reimbursements` e `DELETE /finance/reimbursements/{id}`: liga e desfaz.
- `PUT /finance/reconciliation/{id}/own-money`: é dinheiro da pessoa que mudou de lugar.
- `PUT /finance/reconciliation/{id}/share`: a parte da pessoa num gasto dividido.
- `POST /finance/reconciliation/guesses`: aceita as categorias sugeridas.
- `GET /finance/moved`: guardado e retirado, mês a mês (categorias fora dos totais).
- `GET /finance/box-uses`, `GET .../{id}/options` e `PUT .../{id}`: as compras que cada resgate
  da caixinha pagou.
- `GET`/`POST /finance/savings`: os movimentos de caixinha achados e a confirmação deles.

Lançamento de outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import require_web_client
from carteira.api.report_gate import ReportGate, get_finance_savings_gate
from carteira.api.routes.finance import (
    CategoryTotalOut,
    CreatedOut,
    Fin,
    TransactionOut,
    calendar_month,
    finance_errors,
    finance_id,
    finance_slot,
    transaction_out,
)
from carteira.application.finance import box_uses as box_cases
from carteira.application.finance import moved as moved_cases
from carteira.application.finance import reconciliation as cases
from carteira.application.finance import savings as savings_cases
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.guess import Source
from carteira.domain.finance.matching import MAX_IN_SUM, Reason
from carteira.domain.finance.reimbursements import InvalidReimbursementError
from carteira.domain.finance.rules import MAX_PATTERN

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])
Month = Annotated[str, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
SavingsGate = Annotated[ReportGate, Depends(get_finance_savings_gate)]


@contextmanager
def _errors() -> Iterator[None]:
    with finance_errors():
        try:
            yield
        except InvalidReimbursementError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


class ReimbursementOut(BaseModel):
    id: uuid.UUID
    expense: TransactionOut
    income: TransactionOut
    amount: str


class ReceivableOut(BaseModel):
    expense: TransactionOut
    missing: str


class SuggestionOut(BaseModel):
    income_id: uuid.UUID
    expense: TransactionOut
    reason: Reason


class SumOut(BaseModel):
    """Entradas do mês que, juntas, fecham um gasto."""

    expense: TransactionOut
    income_ids: list[uuid.UUID]


class GuessOut(BaseModel):
    transaction_id: uuid.UUID
    kind: CategoryKind
    # Nula: aceitar cria a categoria.
    category_id: uuid.UUID | None
    name: str
    source: Source


class GuessIn(BaseModel):
    transaction_id: uuid.UUID
    kind: CategoryKind
    name: Annotated[str, Field(min_length=1, max_length=40)]


class GuessesIn(BaseModel):
    items: list[GuessIn] = Field(min_length=1, max_length=500)


class BoxUseOut(BaseModel):
    withdrawal: TransactionOut
    expenses: list[TransactionOut]
    suggested: bool


class BoxUsesOut(BaseModel):
    items: list[BoxUseOut]
    covered: str


class BoxUsesIn(BaseModel):
    # Vazia desfaz.
    expense_ids: list[uuid.UUID] = Field(max_length=box_cases.MAX_USES)


class MovedMonthOut(BaseModel):
    month: str
    stored: str
    taken: str


class MovedCategoryOut(BaseModel):
    category_id: uuid.UUID | None  # nulo: foi para a corretora `account_id`
    account_id: uuid.UUID | None
    stored: str
    taken: str
    count: int


class MovedMoneyOut(BaseModel):
    months: list[MovedMonthOut]
    categories: list[MovedCategoryOut]
    total_stored: str
    total_taken: str


class OtherMonthOut(BaseModel):
    month: str
    count: int


class MatchOut(BaseModel):
    transaction: TransactionOut
    reason: Reason | None


class MatchesOut(BaseModel):
    items: list[MatchOut]
    more: bool


class ReconciliationOut(BaseModel):
    totals: list[CategoryTotalOut]
    transactions: list[TransactionOut]
    # Ids de `transactions` que ainda não dizem o que são.
    pending: list[uuid.UUID]
    suggestions: list[SuggestionOut]
    sums: list[SumOut]
    guesses: list[GuessOut]
    reimbursements: list[ReimbursementOut]
    # De todos os meses: gastos divididos que ainda não voltaram inteiros.
    receivable: list[ReceivableOut]
    # Quantas faltam resolver nos outros meses, do mais antigo para o mais novo.
    other_months: list[OtherMonthOut]


class ReimbursementIn(BaseModel):
    expense_id: uuid.UUID
    income_id: uuid.UUID
    # Sem valor: o maior possível (o que sobra do gasto ou da entrada).
    amount: Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=2)] | None = None


class ShareIn(BaseModel):
    # Nulo desfaz a divisão.
    own_share: Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=2)] | None


class MovedOut(BaseModel):
    stored: str
    taken: str
    count: int


class BoxOut(MovedOut):
    pattern: str


class SavingsOut(BaseModel):
    found: list[BoxOut]
    month: MovedOut


class SavingsIn(BaseModel):
    patterns: list[Annotated[str, Field(min_length=1, max_length=MAX_PATTERN)]] = Field(
        min_length=1, max_length=20
    )


class ChangedOut(BaseModel):
    changed: int


@router.get("/reconciliation")
def reconciliation(fin: Fin, month: Month) -> ReconciliationOut:
    with _errors():
        found = cases.reconciliation(fin, calendar_month(month))
    return ReconciliationOut(
        totals=[
            CategoryTotalOut(
                category_id=t.category_id,
                kind=t.kind.value,
                currency=t.currency.value,
                total=f"{t.total:.2f}",
                count=t.count,
            )
            for t in found.totals
        ],
        transactions=[transaction_out(item) for item in found.transactions],
        pending=found.pending,
        suggestions=[
            SuggestionOut(income_id=s.income_id, expense=transaction_out(expense), reason=s.reason)
            for s, expense in found.suggestions
        ],
        sums=[
            SumOut(expense=transaction_out(expense), income_ids=ids) for expense, ids in found.sums
        ],
        guesses=[
            GuessOut(
                transaction_id=g.transaction_id,
                kind=g.kind,
                category_id=g.category_id,
                name=g.name,
                source=g.source,
            )
            for g in found.guesses
        ],
        reimbursements=[
            ReimbursementOut(
                id=r.id,
                expense=transaction_out(r.expense),
                income=transaction_out(r.income),
                amount=f"{r.amount:.2f}",
            )
            for r in found.reimbursements
        ],
        receivable=[
            ReceivableOut(expense=transaction_out(r.expense), missing=f"{r.missing:.2f}")
            for r in found.receivable
        ],
        other_months=[OtherMonthOut(month=str(m), count=n) for m, n in found.other_months],
    )


@router.get("/reconciliation/{transaction_id}/matches")
def matches(
    transaction_id: str,
    fin: Fin,
    gate: SavingsGate,
    search: Annotated[str, Query(max_length=60)] = "",
) -> MatchesOut:
    key = finance_id(transaction_id, "Lançamento não encontrado.")
    with finance_slot(gate, fin.user_id), _errors():
        found = cases.matches(fin, key, search)
    return MatchesOut(
        items=[
            MatchOut(transaction=transaction_out(item), reason=reason)
            for item, reason in found.items
        ],
        more=found.more,
    )


@router.post("/reconciliation/guesses", status_code=status.HTTP_204_NO_CONTENT)
def accept_guesses(body: GuessesIn, fin: Fin) -> Response:
    with _errors():
        cases.accept_guesses(fin, [(i.transaction_id, i.kind, i.name) for i in body.items])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/moved")
def moved_money(fin: Fin, month: Month) -> MovedMoneyOut:
    with _errors():
        found = moved_cases.moved_money(fin, calendar_month(month))
    return MovedMoneyOut(
        months=[
            MovedMonthOut(month=str(m.month), stored=f"{m.stored:.2f}", taken=f"{m.taken:.2f}")
            for m in found.months
        ],
        categories=[
            MovedCategoryOut(
                category_id=c.category_id,
                account_id=c.account_id,
                stored=f"{c.stored:.2f}",
                taken=f"{c.taken:.2f}",
                count=c.count,
            )
            for c in found.categories
        ],
        total_stored=f"{found.total_stored:.2f}",
        total_taken=f"{found.total_taken:.2f}",
    )


@router.get("/box-uses")
def box_uses(fin: Fin, month: Month) -> BoxUsesOut:
    with _errors():
        found = box_cases.box_uses(fin, calendar_month(month))
    return BoxUsesOut(
        items=[
            BoxUseOut(
                withdrawal=transaction_out(item.withdrawal),
                expenses=[transaction_out(e) for e in item.expenses],
                suggested=item.suggested,
            )
            for item in found.items
        ],
        covered=f"{found.covered:.2f}",
    )


@router.get("/box-uses/{withdrawal_id}/options")
def box_use_options(withdrawal_id: str, fin: Fin) -> list[TransactionOut]:
    with _errors():
        found = box_cases.options(fin, finance_id(withdrawal_id, "Lançamento não encontrado."))
    return [transaction_out(item) for item in found]


@router.put("/box-uses/{withdrawal_id}", status_code=status.HTTP_204_NO_CONTENT)
def set_box_uses(withdrawal_id: str, body: BoxUsesIn, fin: Fin) -> Response:
    with _errors():
        box_cases.set_uses(
            fin, finance_id(withdrawal_id, "Lançamento não encontrado."), body.expense_ids
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/reconciliation/{transaction_id}/own-money", status_code=status.HTTP_204_NO_CONTENT)
def mark_own_money(transaction_id: str, fin: Fin) -> Response:
    with _errors():
        cases.mark_own_money(fin, finance_id(transaction_id, "Lançamento não encontrado."))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/reconciliation/{transaction_id}/share", status_code=status.HTTP_204_NO_CONTENT)
def share_expense(transaction_id: str, body: ShareIn, fin: Fin) -> Response:
    with _errors():
        cases.share_expense(
            fin, finance_id(transaction_id, "Lançamento não encontrado."), body.own_share
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/reimbursements", status_code=status.HTTP_201_CREATED)
def link_reimbursement(body: ReimbursementIn, fin: Fin) -> CreatedOut:
    with _errors():
        return CreatedOut(
            id=cases.link_reimbursement(fin, body.expense_id, body.income_id, body.amount)
        )


class SeveralReimbursementsIn(BaseModel):
    expense_id: uuid.UUID
    income_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_IN_SUM)


@router.post("/reimbursements/several", status_code=status.HTTP_204_NO_CONTENT)
def link_several(body: SeveralReimbursementsIn, fin: Fin) -> Response:
    """Todas as entradas ao mesmo gasto, ou nenhuma."""
    with _errors():
        cases.link_several(fin, body.expense_id, body.income_ids)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/reimbursements/{reimbursement_id}", status_code=status.HTTP_204_NO_CONTENT)
def unlink_reimbursement(reimbursement_id: str, fin: Fin) -> Response:
    with _errors():
        cases.unlink_reimbursement(fin, finance_id(reimbursement_id, "Reembolso não encontrado."))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _moved(moved: savings_cases.Moved) -> dict[str, str | int]:
    return {
        "stored": f"{moved.stored:.2f}",
        "taken": f"{moved.taken:.2f}",
        "count": moved.count,
    }


@router.get("/savings")
def savings(fin: Fin, gate: SavingsGate, month: Month) -> SavingsOut:
    with finance_slot(gate, fin.user_id), _errors():
        found = savings_cases.savings(fin, calendar_month(month))
    return SavingsOut(
        found=[
            BoxOut.model_validate({"pattern": g.pattern, **_moved(g.moved)}) for g in found.found
        ],
        month=MovedOut.model_validate(_moved(found.month)),
    )


@router.post("/savings")
def leave_out(body: SavingsIn, fin: Fin) -> ChangedOut:
    with _errors():
        return ChangedOut(changed=savings_cases.leave_out(fin, body.patterns))
