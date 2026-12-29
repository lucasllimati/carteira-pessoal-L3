"""Cartão de crédito em Finanças (F2): a fatura de um mês e o pagamento.

- **Fatura de (ano, mês)**: a que vence nesse mês. Entram as compras e estornos do
  cartão entre o fechamento anterior (inclusive) e este fechamento (exclusive), fora as
  transferências (pagamentos). O total é o que se deve (compras menos estornos).
- **Fatura escolhida** (`invoice_month`): perto do fechamento, a compra pode cair na fatura
  vizinha; a escolha da pessoa vale no lugar do dia.
- **Pago**: os créditos de transferência no cartão (pagamento ligado a uma conta) entre
  este fechamento e o seguinte. Situação: aberta (antes do fechamento), paga (pagamentos
  cobrem o total), atrasada (passou do vencimento) ou fechada.
- **Parcelas previstas**: as que faltam das compras parceladas do cartão (só mostradas;
  não são lançamentos e não entram no resumo do mês).
- **Pagar**: cria a saída na conta que paga e a entrada no cartão, já ligadas como
  transferência (não é gasto: as compras já contaram).
- **Conferir**: a pessoa diz o total que o banco mostra; a diferença e onde ela pode estar são
  derivadas na leitura.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.finance import NewTransaction
from carteira.adapters.persistence.models import (
    FinanceAccountRow,
    FinanceInvoiceCheckRow,
    FinanceTransactionRow,
)
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import (
    MAX_TRANSACTIONS,
    TransactionView,
    refuse_if_closed,
    suggested_pairs,
    view,
)
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.cards import (
    CardEntry,
    LimitUsage,
    ProjectedInstallment,
    add_months,
    billed_on,
    invoice_closing_on,
    limit_usage,
    project_installments,
)
from carteira.domain.finance.invoice_check import Hint, Purchase, hints
from carteira.domain.finance.transfers import MAX_DAYS
from carteira.domain.ledger import require_business_date
from carteira.domain.money import Currency

_HISTORY_MONTHS = 48  # parcelas olham para trás no máximo isto (o maior parcelamento)
# Até onde procurar, na fatura vizinha, a compra que explica a diferença.
_NEAR = timedelta(days=10)
_MIN_YEAR, _MAX_YEAR = 1971, 2099  # a fatura olha um mês antes e um depois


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
    pending_transfers: int = 0  # pagamentos do extrato ainda não ligados ao cartão
    limit: LimitUsage | None = None  # hoje, não no mês da fatura; sem limite cadastrado, None
    check: "InvoiceCheck | None" = None  # o total que a pessoa viu no banco


def _card_or_raise(fin: Finance, card_id: uuid.UUID) -> FinanceAccountRow:
    row = fin.repo.account(fin.user_id, card_id)
    if row is None or row.kind != AccountKind.CREDIT_CARD.value:
        raise FinanceNotFoundError("Cartão não encontrado.")
    return row


def _billed(card: FinanceAccountRow, row: FinanceTransactionRow) -> date:
    """O dia que decide a fatura, com a escolha da pessoa."""
    return billed_on(
        row.posted_on,
        row.invoice_month,
        closing_day=card.closing_day or 1,
        due_day=card.due_day or 1,
    )


def invoice(fin: Finance, card_id: uuid.UUID, year: int, month: int, today: date) -> InvoiceView:
    if not (_MIN_YEAR <= year <= _MAX_YEAR):
        raise InvalidFinanceInputError("Mês fora do intervalo aceito.")
    card = _card_or_raise(fin, card_id)
    closing_day, due_day = card.closing_day or 1, card.due_day or 1
    this = invoice_closing_on(year, month, closing_day=closing_day, due_day=due_day)
    seen = _check_of(fin, card.id, date(year, month, 1))
    before = add_months(date(year, month, 1), -1)
    previous = invoice_closing_on(
        before.year, before.month, closing_day=closing_day, due_day=due_day
    )
    after = add_months(date(year, month, 1), 1)
    following = invoice_closing_on(
        after.year, after.month, closing_day=closing_day, due_day=due_day
    )
    currency = Currency(card.currency)
    # As linhas (que precisam ser decifradas) vão só até o maior parcelamento para trás; o
    # que se deve e o que se pagou, de todo o histórico, o banco soma.
    oldest = add_months(this.closing, -_HISTORY_MONTHS)
    rows = fin.repo.transactions(
        fin.user_id, account_id=card.id, start=oldest, end=following.closing
    )
    purchases = [row for row in rows if row.transfer_id is None]
    entries = [
        view(fin, row, currency, card=card)
        for row in purchases
        if previous.closing <= _billed(card, row) < this.closing
    ]
    total = -sum((item.amount.amount for item in entries), Decimal(0))
    # Pelo saldo do cartão: tudo o que se deve até este fechamento menos tudo o que se
    # pagou até o próximo. Pagamento antecipado, parcial ou com sobra conta certo; o que
    # falta de faturas anteriores aparece aqui até ser pago.
    # Todas as compras contam, mesmo as de antes da data do saldo inicial: o cartão é
    # cadastrado hoje e a fatura antiga importada depois (o saldo inicial do cartão, uma
    # dívida que já existia, soma-se a elas).
    bought, payments = fin.repo.card_sums(
        fin.user_id, card.id, bought_before=this.closing, paid_before=following.closing
    )
    # O banco soma pelo dia da compra: aqui entram e saem as que a pessoa pôs na fatura vizinha.
    for row in purchases:
        inside, counted = _billed(card, row) < this.closing, row.posted_on < this.closing
        if inside != counted:
            bought += row.amount if inside else -row.amount
    owed = -card.opening_balance - bought
    remaining = min(max(owed - payments, Decimal(0)), max(total, Decimal(0)))
    paid = max(total, Decimal(0)) - remaining
    history = [
        CardEntry(_billed(card, row), row.amount, fin.open(DESCRIPTION, row.description))
        for row in purchases
        if row.amount < 0 and oldest <= _billed(card, row) < this.closing
    ]
    status = (
        "open"
        if today < this.closing
        else "paid"
        if remaining <= 0
        else "overdue"
        if today > this.due
        else "closed"
    )
    projected = project_installments(history, previous.closing, this.closing)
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
        pending_transfers=_pending(fin, card, previous.closing, following.closing),
        limit=_limit(fin, card, today),
        check=None
        if seen is None
        else _compared(
            fin, card, seen.total, total, purchases, projected, previous.closing, this.closing
        ),
    )


@dataclass(frozen=True, slots=True)
class InvoiceCheck:
    bank_total: Decimal
    difference: Decimal  # banco menos app; zero: bate
    hints: list[Hint]


def _check_of(fin: Finance, card_id: uuid.UUID, month: date) -> FinanceInvoiceCheckRow | None:
    return next(
        (
            row
            for row in fin.repo.invoice_checks(fin.user_id)
            if (row.account_id, row.month) == (card_id, month)
        ),
        None,
    )


def _compared(  # noqa: PLR0917 - o que a fatura já calculou
    fin: Finance,
    card: FinanceAccountRow,
    bank: Decimal,
    total: Decimal,
    purchases: Sequence[FinanceTransactionRow],
    projected: Sequence[ProjectedInstallment],
    start: date,
    end: date,
) -> InvoiceCheck:
    difference = bank - total
    # Só quem tem o valor da diferença interessa: o resto não é decifrado.
    wanted = [row for row in purchases if abs(row.amount) == abs(difference) and row.amount < 0]
    inside, near = [], []
    for row in wanted:
        item = Purchase(row.id, fin.open(DESCRIPTION, row.description), row.amount)
        if start <= (billed := _billed(card, row)) < end:
            inside.append(item)
        elif start - _NEAR <= billed < end + _NEAR:
            near.append(item)
    expected = [(p.text, p.amount) for p in projected]
    return InvoiceCheck(bank, difference, hints(difference, inside, near, expected))


def check_invoice(
    fin: Finance, card_id: uuid.UUID, month: YearMonth, total: Decimal | None
) -> None:
    """Guarda quanto o banco mostra na fatura que vence em `month`. Nulo apaga."""
    if not (_MIN_YEAR <= month.year <= _MAX_YEAR):
        raise InvalidFinanceInputError("Mês fora do intervalo aceito.")
    fin.repo.lock_user(fin.user_id)
    card = _card_or_raise(fin, card_id)
    row = _check_of(fin, card.id, month.first_day())
    if total is None:
        if row is not None:
            fin.repo.delete_invoice_check(row)
        return
    if row is not None:
        row.total = total
    else:
        fin.repo.add_invoice_check(
            FinanceInvoiceCheckRow(
                user_id=fin.user_id, account_id=card.id, month=month.first_day(), total=total
            )
        )
    fin.audit.record(fin.user_id, "finance.invoice_checked", "fatura conferida")


UPCOMING = 6


@dataclass(frozen=True, slots=True)
class UpcomingInvoice:
    month: YearMonth  # o do vencimento
    due: date
    purchases: Decimal  # o que já foi lançado (compras menos estornos)
    installments: Decimal  # as parcelas que ainda vão chegar


def upcoming_invoices(fin: Finance, card_id: uuid.UUID, month: YearMonth) -> list[UpcomingInvoice]:
    """O que já está comprometido nas `UPCOMING` faturas a partir da que vence em `month`,
    com uma leitura só dos lançamentos do cartão."""
    if not (_MIN_YEAR <= month.year < _MAX_YEAR):
        raise InvalidFinanceInputError("Mês fora do intervalo aceito.")
    card = _card_or_raise(fin, card_id)
    days = {"closing_day": card.closing_day or 1, "due_day": card.due_day or 1}
    months = [month.shift(offset) for offset in range(-1, UPCOMING)]
    cycles = [invoice_closing_on(m.year, m.month, **days) for m in months]
    rows = [
        CardEntry(_billed(card, row), row.amount, fin.open(DESCRIPTION, row.description))
        for row in fin.repo.transactions(
            fin.user_id,
            account_id=card.id,
            start=add_months(cycles[0].closing, -_HISTORY_MONTHS),
            # Um mês a mais: a compra depois do fechamento que a pessoa pôs na última fatura.
            end=add_months(cycles[-1].closing, 1),
        )
        if row.transfer_id is None
    ]
    found = []
    for index, cycle in enumerate(cycles[1:]):
        start, end = cycles[index].closing, cycle.closing
        history = [e for e in rows if e.amount < 0 and e.posted_on < end]
        found.append(
            UpcomingInvoice(
                months[index + 1],
                cycle.due,
                -sum((e.amount for e in rows if start <= e.posted_on < end), Decimal(0)),
                -sum((p.amount for p in project_installments(history, start, end)), Decimal(0)),
            )
        )
    return found


def _limit(fin: Finance, card: FinanceAccountRow, today: date) -> LimitUsage | None:
    """O limite comprometido hoje: a dívida do cartão (saldo inicial e todos os
    movimentos até hoje, pagamentos inclusive) mais as parcelas que ainda vêm depois de
    hoje (o banco já as reserva no limite)."""
    if card.credit_limit is None or card.credit_limit <= 0:
        return None
    rows = fin.repo.transactions(
        fin.user_id, account_id=card.id, start=add_months(today, -_HISTORY_MONTHS), end=today
    )
    history = [
        CardEntry(row.posted_on, row.amount, fin.open(DESCRIPTION, row.description))
        for row in rows
        if row.transfer_id is None and row.amount < 0
    ]
    upcoming = -sum(
        (p.amount for p in project_installments(history) if p.posted_on > today), Decimal(0)
    )
    debt = -card.opening_balance - fin.repo.moved_until(fin.user_id, card.id, today)
    return limit_usage(card.credit_limit, debt=debt, upcoming=upcoming)


def _pending(fin: Finance, card: FinanceAccountRow, start: date, end: date) -> int:
    """Pagamentos do extrato ainda não ligados: pares sugeridos que tocam o cartão. Sem
    a ligação, o crédito conta como estorno e a fatura não aparece paga."""
    window = timedelta(days=MAX_DAYS)
    rows, pairs = suggested_pairs(fin, start - window, end + window)
    return sum(1 for out, inn in pairs if card.id in {rows[out].account_id, rows[inn].account_id})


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
    if payer.is_archived:
        raise FinanceConflictError("A conta está arquivada: escolha outra para pagar.")
    refuse_if_closed(fin, posted_on)
    if any(
        row.transfer_id is not None and row.amount == amount and row.origin == "manual"
        for row in fin.repo.transactions(
            fin.user_id, account_id=card.id, start=posted_on, end=posted_on
        )
    ):
        # Duas abas ou um reenvio: o mesmo pagamento no mesmo dia não entra duas vezes.
        raise FinanceConflictError("Já há um pagamento igual nesta data.")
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
