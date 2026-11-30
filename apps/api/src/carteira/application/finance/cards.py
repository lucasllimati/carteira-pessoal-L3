"""Cartão de crédito em Finanças (F2): a fatura de um mês e o pagamento.

- **Fatura de (ano, mês)**: a que vence nesse mês. Entram as compras e estornos do
  cartão entre o fechamento anterior (inclusive) e este fechamento (exclusive), fora as
  transferências (pagamentos). O total é o que se deve (compras menos estornos).
- **Pago**: os créditos de transferência no cartão (pagamento ligado a uma conta) entre
  este fechamento e o seguinte. Situação: aberta (antes do fechamento), paga (pagamentos
  cobrem o total), atrasada (passou do vencimento) ou fechada.
- **Parcelas previstas**: as que faltam das compras parceladas do cartão (só mostradas;
  não são lançamentos e não entram no resumo do mês).
- **Pagar**: cria a saída na conta que paga e a entrada no cartão, já ligadas como
  transferência (não é gasto: as compras já contaram).
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.finance import NewTransaction
from carteira.adapters.persistence.models import FinanceAccountRow
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import (
    MAX_TRANSACTIONS,
    TransactionView,
    view,
)
from carteira.application.limits import require_room
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.cards import (
    CardEntry,
    ProjectedInstallment,
    add_months,
    invoice_closing_on,
    invoice_of,
    project_installments,
)
from carteira.domain.ledger import require_business_date
from carteira.domain.money import Currency

_HISTORY_MONTHS = 48  # parcelas olham para trás no máximo isto (o maior parcelamento)


@dataclass(frozen=True, slots=True)
class InvoiceView:
    card_id: uuid.UUID
    year: int
    month: int
    closing: date
    due: date
    previous_closing: date
    currency: Currency
    total: Decimal  # o que se deve: compras menos estornos
    paid: Decimal
    status: str  # open, closed, paid, overdue
    entries: list[TransactionView]
    projected: list[ProjectedInstallment]


def _card_or_raise(fin: Finance, card_id: uuid.UUID) -> FinanceAccountRow:
    row = fin.repo.account(fin.user_id, card_id)
    if row is None or row.kind != AccountKind.CREDIT_CARD.value:
        raise FinanceNotFoundError("Cartão não encontrado.")
    return row


def invoice(fin: Finance, card_id: uuid.UUID, year: int, month: int, today: date) -> InvoiceView:
    card = _card_or_raise(fin, card_id)
    closing_day, due_day = card.closing_day or 1, card.due_day or 1
    this = invoice_closing_on(year, month, closing_day=closing_day, due_day=due_day)
    before = add_months(date(year, month, 1), -1)
    previous = invoice_closing_on(
        before.year, before.month, closing_day=closing_day, due_day=due_day
    )
    after = add_months(date(year, month, 1), 1)
    following = invoice_closing_on(
        after.year, after.month, closing_day=closing_day, due_day=due_day
    )
    currency = Currency(card.currency)
    rows = fin.repo.transactions(
        fin.user_id,
        account_id=card.id,
        start=add_months(previous.closing, -_HISTORY_MONTHS),
        end=following.closing,
    )
    entries = [
        view(fin, row, currency)
        for row in rows
        if previous.closing <= row.posted_on < this.closing and row.transfer_id is None
    ]
    paid = sum(
        (
            row.amount
            for row in rows
            if row.transfer_id is not None
            and row.amount > 0
            and this.closing <= row.posted_on < following.closing
        ),
        Decimal(0),
    )
    total = -sum((item.amount.amount for item in entries), Decimal(0))
    history = [
        CardEntry(row.posted_on, row.amount, fin.open(DESCRIPTION, row.description))
        for row in rows
        if row.transfer_id is None and row.posted_on < this.closing
    ]
    projected = [
        item
        for item in project_installments(history)
        if invoice_of(item.posted_on, closing_day=closing_day, due_day=due_day) == this
    ]
    status = (
        "open"
        if today < this.closing
        else "paid"
        if paid >= total
        else "overdue"
        if today > this.due
        else "closed"
    )
    return InvoiceView(
        card_id=card.id,
        year=year,
        month=month,
        closing=this.closing,
        due=this.due,
        previous_closing=previous.closing,
        currency=currency,
        total=total,
        paid=paid,
        status=status,
        entries=entries,
        projected=projected,
    )


def pay_invoice(
    fin: Finance,
    card_id: uuid.UUID,
    *,
    from_account_id: uuid.UUID,
    amount: Decimal,
    posted_on: date,
) -> uuid.UUID:
    """O pagamento: saída na conta, entrada no cartão, ligadas como transferência."""
    require_business_date(posted_on, "data do pagamento")
    if amount <= 0 or amount >= Decimal("1e13") or amount != round(amount, 2):
        raise FinanceConflictError("Valor do pagamento: positivo, até 2 casas.")
    fin.repo.lock_user(fin.user_id)
    card = _card_or_raise(fin, card_id)
    payer = fin.repo.account(fin.user_id, from_account_id)
    if payer is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    if payer.kind == AccountKind.CREDIT_CARD.value or payer.currency != card.currency:
        raise FinanceConflictError("A fatura é paga por uma conta (não cartão) da mesma moeda.")
    require_room(fin.repo.count_transactions(fin.user_id), 2, MAX_TRANSACTIONS)
    text = f"Pagamento da fatura {card.name}"
    ids = fin.repo.add_transactions(
        fin.user_id,
        None,
        [
            NewTransaction(
                account_id=account,
                posted_on=posted_on,
                amount=value,
                description=fin.seal(DESCRIPTION, text),
                dedupe_key=fin.mac("finance-dedupe", f"manual|{uuid.uuid4()}"),
                origin="manual",
            )
            for account, value in ((payer.id, -amount), (card.id, amount))
        ],
    )
    group = fin.repo.link_transfer(fin.user_id, ids)
    fin.audit.record(fin.user_id, "finance.invoice_paid", "pagamento de fatura")
    return group
