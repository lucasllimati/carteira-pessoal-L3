"""Dívidas e financiamentos (ideia B2, ADR 0034): tabela SAC ou Price, em reais.

- **Price:** parcela igual todo mês, `P * i / (1 - (1 + i)^-n)`. **SAC:** a parte que abate a
  dívida é igual todo mês (`P / n`) e a parcela cai com os juros.
- Juros do mês = saldo vezes a taxa do mês. Cada valor é arredondado a centavos, meio para
  o par, e a última parcela fecha o que sobrar.
- Taxa ao ano é a **efetiva**: `(1 + a)^(1/12) - 1` ao mês.
- É a conta do contrato sem correção pela TR, seguro, tarifa nem atraso: o banco pode mostrar
  outro saldo, e aí vale o que a pessoa informar (`Loan.balance` a partir de `paid`).
- **Amortizar:** abate o saldo hoje e mantém a parcela (acaba antes) ou o prazo (parcela menor).
  Abater a dívida rende a taxa dela, sem imposto: é com isso que se compara um investimento.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from enum import StrEnum

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

_CENT = Decimal("0.01")
_HUNDRED = Decimal(100)
MAX_INSTALLMENTS = 480  # 40 anos


class Method(StrEnum):
    PRICE = "price"
    SAC = "sac"


class RatePeriod(StrEnum):
    MONTH = "month"
    YEAR = "year"


@dataclass(frozen=True, slots=True)
class Installment:
    number: int
    payment: Decimal
    interest: Decimal
    principal: Decimal
    balance: Decimal  # depois de pagar


def monthly_rate(pct: Decimal, period: RatePeriod) -> Decimal:
    """A taxa do mês como fração (1% = 0.01)."""
    if pct < 0:
        raise ValueError("negative rate")
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        rate = pct / _HUNDRED
        return rate if period is RatePeriod.MONTH else (1 + rate) ** (Decimal(1) / 12) - 1


def yearly_pct(rate: Decimal) -> Decimal:
    """A taxa do mês (fração) em % ao ano, para comparar com um investimento."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return ((1 + rate) ** 12 - 1) * _HUNDRED


def _payment(balance: Decimal, rate: Decimal, months: int) -> Decimal:
    if rate == 0:
        return (balance / months).quantize(_CENT)
    return (balance * rate / (1 - (1 + rate) ** -months)).quantize(_CENT)


def schedule(
    method: Method, balance: Decimal, rate: Decimal, months: int, *, first_number: int = 1
) -> list[Installment]:
    """As `months` parcelas a partir de um saldo."""
    if balance <= 0:
        return []
    if not 1 <= months <= MAX_INSTALLMENTS:
        raise ValueError("months out of range")
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        fixed = (
            _payment(balance, rate, months)
            if method is Method.PRICE
            else (balance / months).quantize(_CENT)
        )
        return _run(method, balance, rate, fixed, limit=months, first_number=first_number)


def _run(
    method: Method,
    balance: Decimal,
    rate: Decimal,
    fixed: Decimal,
    *,
    limit: int,
    first_number: int = 1,
) -> list[Installment]:
    """Paga até zerar, em no máximo `limit` parcelas. `fixed`: a parcela (Price) ou a parte que
    abate (SAC)."""
    rows: list[Installment] = []
    left = balance
    for index in range(limit):
        interest = (left * rate).quantize(_CENT)
        principal = fixed - interest if method is Method.PRICE else fixed
        if index == limit - 1 or principal >= left:
            principal = left
        left -= principal
        rows.append(
            Installment(first_number + index, principal + interest, interest, principal, left)
        )
        if left == 0:
            break
    return rows


@dataclass(frozen=True, slots=True)
class Loan:
    method: Method
    amount: Decimal
    rate: Decimal  # do mês, em fração
    months: int
    # Saldo informado pelo banco depois de `paid` parcelas; sem ele, vale a conta do contrato.
    balance: Decimal | None = None
    paid: int = 0

    def __post_init__(self) -> None:
        if self.amount <= 0 or not 1 <= self.months <= MAX_INSTALLMENTS:
            raise ValueError("invalid loan")
        if self.balance is not None and (self.balance < 0 or not 0 <= self.paid < self.months):
            raise ValueError("invalid balance")


def loan_schedule(loan: Loan) -> list[Installment]:
    """O contrato inteiro. Com saldo informado, as parcelas depois dele são recalculadas."""
    rows = schedule(loan.method, loan.amount, loan.rate, loan.months)
    if loan.balance is None:
        return rows
    before = rows[: loan.paid]
    if before:
        before[-1] = replace(before[-1], balance=loan.balance)
    after = schedule(
        loan.method, loan.balance, loan.rate, loan.months - loan.paid, first_number=loan.paid + 1
    )
    return before + after


@dataclass(frozen=True, slots=True)
class LoanState:
    paid: int
    balance: Decimal
    interest_paid: Decimal
    interest_left: Decimal
    next: Installment | None


def state_after(loan: Loan, rows: Sequence[Installment], paid: int) -> LoanState:
    """Depois de `paid` parcelas."""
    done, left = rows[:paid], rows[paid:]
    start = loan.amount if loan.balance is None else loan.balance
    balance = done[-1].balance if done else start
    return LoanState(
        paid=len(done),
        balance=balance,
        interest_paid=sum((r.interest for r in done), Decimal(0)),
        interest_left=sum((r.interest for r in left), Decimal(0)),
        next=left[0] if left else None,
    )


@dataclass(frozen=True, slots=True)
class Outcome:
    months: int  # quantas parcelas ainda ficam
    payment: Decimal  # a próxima (zero = quitou)
    interest: Decimal  # quanto ainda paga de juros
    interest_saved: Decimal


@dataclass(frozen=True, slots=True)
class Prepayment:
    shorter: Outcome  # mantém a parcela, acaba antes
    lighter: Outcome  # mantém o prazo, parcela menor


def prepay(
    method: Method, rate: Decimal, left: Sequence[Installment], extra: Decimal
) -> Prepayment:
    """`left`: as parcelas que faltam hoje. `extra` vai inteiro para abater o saldo."""
    if not left:
        raise ValueError("nothing left to pay")
    first = left[0]
    balance = first.balance + first.principal
    if not 0 < extra <= balance:
        raise ValueError("extra out of range")
    interest = sum((r.interest for r in left), Decimal(0))
    rest = balance - extra
    if rest == 0:
        done = Outcome(0, Decimal(0), Decimal(0), interest)
        return Prepayment(done, done)
    fixed = first.payment if method is Method.PRICE else first.principal
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        shorter = _run(method, rest, rate, fixed, limit=len(left))
    lighter = schedule(method, rest, rate, len(left))
    return Prepayment(_outcome(shorter, interest), _outcome(lighter, interest))


def _outcome(rows: Sequence[Installment], before: Decimal) -> Outcome:
    interest = sum((r.interest for r in rows), Decimal(0))
    return Outcome(len(rows), rows[0].payment, interest, before - interest)
