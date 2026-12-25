"""Dívidas e financiamentos (B2, ADR 0034): cadastro do contrato, situação de hoje e a conta de
amortizar. A regra está em `domain.finance.loans`.

- Nome cifrado; o resto são números do contrato. Teto de `MAX_LOANS` por pessoa.
- **Parcelas pagas:** as que já venceram até hoje (o app supõe que estão em dia).
- **Saldo do banco:** se a pessoa informa um saldo e a data dele, as parcelas depois dessa data
  são recalculadas a partir dele.
- Não entra no patrimônio: a casa ou o carro financiado também não está lá.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceLoanRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.budgets import MAX_AMOUNT
from carteira.application.finance.context import Finance, FinanceNotFoundError
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.loans import (
    MAX_INSTALLMENTS,
    Installment,
    Loan,
    LoanState,
    Method,
    Prepayment,
    RatePeriod,
    loan_schedule,
    monthly_rate,
    prepay,
    state_after,
    yearly_pct,
)
from carteira.domain.finance.recurring import occurrence_date

NAME = "finance_loans.name"
MAX_LOANS = 50
MAX_NAME = 80
MAX_RATE_PCT = Decimal(1000)
_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class LoanInput:
    name: str
    method: Method
    amount: Decimal
    rate_pct: Decimal
    rate_period: RatePeriod
    months: int
    first_due: date
    balance: Decimal | None = None
    balance_on: date | None = None


@dataclass(frozen=True, slots=True)
class LoanView:
    id: uuid.UUID
    data: LoanInput
    state: LoanState
    next_due: date | None
    last_due: date
    yearly_pct: Decimal


def due_date(first: date, index: int) -> date:
    """O vencimento da parcela `index` (0 = a primeira); em mês mais curto, o último dia."""
    return occurrence_date(YearMonth.from_date(first).shift(index), first.day)


def paid_until(first: date, months: int, day: date) -> int:
    """Quantas parcelas já venceram até `day`, inclusive."""
    if day < first:
        return 0
    elapsed = (day.year - first.year) * 12 + day.month - first.month
    return min(elapsed + (1 if due_date(first, elapsed) <= day else 0), months)


def _loan(data: LoanInput) -> Loan:
    paid = 0
    if data.balance is not None and data.balance_on is not None:
        paid = paid_until(data.first_due, data.months, data.balance_on)
    rate = monthly_rate(data.rate_pct, data.rate_period)
    return Loan(data.method, data.amount, rate, data.months, data.balance, paid)


def _validate(data: LoanInput, today: date) -> str:
    name = data.name.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise InvalidFinanceInputError(f"Dívida: dê um nome de até {MAX_NAME} caracteres.")
    values = [data.amount] if data.balance is None else [data.amount, data.balance]
    if any(not 0 < v <= MAX_AMOUNT or v != v.quantize(_CENT) for v in values):
        raise InvalidFinanceInputError("Dívida: valores positivos, até 2 casas.")
    if not 0 <= data.rate_pct <= MAX_RATE_PCT:
        raise InvalidFinanceInputError("Dívida: a taxa vai de 0% a 1.000%.")
    if not 1 <= data.months <= MAX_INSTALLMENTS:
        raise InvalidFinanceInputError(f"Dívida: de 1 a {MAX_INSTALLMENTS} parcelas.")
    if (data.balance is None) != (data.balance_on is None):
        raise InvalidFinanceInputError("Dívida: informe o saldo do banco junto com a data dele.")
    if data.balance_on is not None:
        if data.balance_on > today:
            raise InvalidFinanceInputError("Dívida: a data do saldo não pode ser futura.")
        if paid_until(data.first_due, data.months, data.balance_on) >= data.months:
            raise InvalidFinanceInputError("Dívida: nessa data todas as parcelas já venceram.")
    return name


def _data(fin: Finance, row: FinanceLoanRow) -> LoanInput:
    return LoanInput(
        name=fin.open(NAME, row.name),
        method=Method(row.method),
        amount=row.amount,
        rate_pct=row.rate_pct,
        rate_period=RatePeriod(row.rate_period),
        months=row.months,
        first_due=row.first_due,
        balance=row.balance,
        balance_on=row.balance_on,
    )


def _view(fin: Finance, row: FinanceLoanRow, today: date) -> LoanView:
    data = _data(fin, row)
    loan = _loan(data)
    paid = paid_until(data.first_due, data.months, today)
    state = state_after(loan, loan_schedule(loan), paid)
    return LoanView(
        id=row.id,
        data=data,
        state=state,
        next_due=None if state.next is None else due_date(data.first_due, state.next.number - 1),
        last_due=due_date(data.first_due, data.months - 1),
        yearly_pct=yearly_pct(loan.rate),
    )


def _row(fin: Finance, loan_id: uuid.UUID) -> FinanceLoanRow:
    row = fin.repo.loan(fin.user_id, loan_id)
    if row is None:
        raise FinanceNotFoundError("Dívida não encontrada.")
    return row


def _fill(fin: Finance, row: FinanceLoanRow, data: LoanInput, name: str) -> None:
    row.name = fin.seal(NAME, name)
    row.method = data.method.value
    row.amount = data.amount
    row.rate_pct = data.rate_pct
    row.rate_period = data.rate_period.value
    row.months = data.months
    row.first_due = data.first_due
    row.balance = data.balance
    row.balance_on = data.balance_on


def list_loans(fin: Finance, today: date) -> list[LoanView]:
    """As que ainda têm parcela primeiro, da maior dívida à menor."""
    views = [_view(fin, row, today) for row in fin.repo.loans(fin.user_id)]
    return sorted(views, key=lambda v: (v.state.next is None, -v.state.balance, str(v.id)))


def loan_inputs(fin: Finance) -> list[LoanInput]:
    return [_data(fin, row) for row in fin.repo.loans(fin.user_id)]


def create_loan(fin: Finance, data: LoanInput, today: date) -> LoanView:
    fin.repo.lock_user(fin.user_id)  # pedidos em paralelo não passam do teto
    name = _validate(data, today)
    require_room(fin.repo.count_loans(fin.user_id), 1, MAX_LOANS)
    row = FinanceLoanRow(user_id=fin.user_id)
    _fill(fin, row, data, name)
    fin.repo.add_loan(row)
    fin.audit.record(fin.user_id, "finance.loan_created", "dívida")
    return _view(fin, row, today)


def update_loan(fin: Finance, loan_id: uuid.UUID, data: LoanInput, today: date) -> LoanView:
    fin.repo.lock_user(fin.user_id)
    row = _row(fin, loan_id)
    _fill(fin, row, data, _validate(data, today))
    fin.audit.record(fin.user_id, "finance.loan_updated", "dívida")
    return _view(fin, row, today)


def delete_loan(fin: Finance, loan_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    fin.repo.delete_loan(_row(fin, loan_id))
    fin.audit.record(fin.user_id, "finance.loan_deleted", "dívida")


def installments(fin: Finance, loan_id: uuid.UUID) -> list[tuple[date, Installment]]:
    """A tabela inteira do contrato, com o vencimento de cada parcela."""
    data = _data(fin, _row(fin, loan_id))
    return [(due_date(data.first_due, r.number - 1), r) for r in loan_schedule(_loan(data))]


def simulate(fin: Finance, loan_id: uuid.UUID, extra: Decimal, today: date) -> Prepayment:
    """Só calcula: nada é gravado."""
    data = _data(fin, _row(fin, loan_id))
    loan = _loan(data)
    left = loan_schedule(loan)[paid_until(data.first_due, data.months, today) :]
    if not left:
        raise InvalidFinanceInputError("Essa dívida já terminou.")
    balance = left[0].balance + left[0].principal
    if not 0 < extra <= balance or extra != extra.quantize(_CENT):
        raise InvalidFinanceInputError("Amortizar: de R$ 0,01 até o saldo da dívida.")
    return prepay(loan.method, loan.rate, left, extra)
