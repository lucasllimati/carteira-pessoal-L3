"""DARF pago: o pagamento informado pela pessoa e a situação de cada mês.

O imposto continua recalculado do ledger a cada consulta (ADR 0007). Só o fato de ter
pago é guardado, como o prejuízo inicial: um dado que só a pessoa conhece. Por pessoa (o
DARF é do CPF), não por carteira.

Multa e juros são os da guia paga, informados pela pessoa. **Não são calculados**: a regra
de atraso precisa de fonte legal e vigência conferidas (skill `tax-rules`).
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from carteira.adapters.persistence.models import DarfPaymentRow
from carteira.adapters.persistence.repositories import TaxRepository
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError


class DarfStatus(StrEnum):
    NOTHING_DUE = "nothing_due"  # DARF zero e sem pagamento
    DUE = "due"  # a pagar, vence hoje ou depois
    OVERDUE = "overdue"  # venceu sem pagamento
    PAID = "paid"  # principal pago >= DARF calculado
    PAID_PARTIAL = "paid_partial"  # principal pago < DARF calculado (o ledger mudou?)


class InvalidDarfPaymentError(DomainError):
    """Data ou valores do pagamento fora do aceito."""


class DarfPaymentNotFoundError(DomainError):
    """Não há pagamento registrado para o mês."""


@dataclass(frozen=True, slots=True)
class DarfPayment:
    paid_on: date
    principal: Decimal
    fine: Decimal
    interest: Decimal

    @property
    def total(self) -> Decimal:
        return self.principal + self.fine + self.interest


def _payment(row: DarfPaymentRow) -> DarfPayment:
    return DarfPayment(row.paid_on, row.principal, row.fine, row.interest)


def payments_by_month(repo: TaxRepository, user_id: uuid.UUID) -> dict[YearMonth, DarfPayment]:
    return {
        YearMonth.from_date(period): _payment(row) for period, row in repo.payments(user_id).items()
    }


def darf_status(
    darf: Decimal, due_date: date | None, payment: DarfPayment | None, today: date
) -> DarfStatus:
    """Situação do mês: o pagamento informado manda; sem ele, o DARF e o vencimento."""
    if payment is not None:
        return DarfStatus.PAID if payment.principal >= darf else DarfStatus.PAID_PARTIAL
    if darf <= 0 or due_date is None:
        return DarfStatus.NOTHING_DUE
    return DarfStatus.DUE if due_date >= today else DarfStatus.OVERDUE


def record_payment(
    repo: TaxRepository,
    user_id: uuid.UUID,
    month: YearMonth,
    *,
    paid_on: date,
    principal: Decimal,
    fine: Decimal,
    interest: Decimal,
    today: date,
) -> DarfPayment:
    """Grava (ou troca) o pagamento do DARF do mês de apuração."""
    if paid_on > today:
        raise InvalidDarfPaymentError("A data do pagamento não pode ser depois de hoje.")
    if paid_on < month.first_day():
        raise InvalidDarfPaymentError("A data do pagamento não pode ser antes do mês de apuração.")
    if principal <= 0:
        raise InvalidDarfPaymentError("Informe o valor principal pago.")
    repo.save_payment(
        user_id,
        month.first_day(),
        paid_on=paid_on,
        principal=principal,
        fine=fine,
        interest=interest,
    )
    return DarfPayment(paid_on, principal, fine, interest)


def remove_payment(repo: TaxRepository, user_id: uuid.UUID, month: YearMonth) -> None:
    if not repo.delete_payment(user_id, month.first_day()):
        raise DarfPaymentNotFoundError("Não há pagamento registrado para este mês.")
