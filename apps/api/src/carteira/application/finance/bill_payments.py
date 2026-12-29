"""Pagamento de fatura que está contando como gasto: achar e corrigir num toque.

- **Achar:** saídas do mês numa conta, ainda no gasto, com texto ou categoria de fatura
  (`domain/finance/bill_payments.py`). Só quando há um cartão da mesma moeda com compras no
  app: sem elas, o pagamento é o único registro do gasto e tem de continuar contando.
- **Corrigir:** o pagamento vira transferência para o cartão. Se a entrada já veio no extrato
  do cartão, liga nela; senão, cria. A pessoa confirma sempre.
- **Só mudou de lugar:** `move_to_account` faz o mesmo com qualquer conta da pessoa, nos dois
  sentidos (guardou, investiu, sacou da corretora).
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from carteira.adapters.persistence.finance import NewTransaction
from carteira.adapters.persistence.models import FinanceAccountRow, FinanceTransactionRow
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import (
    MAX_TRANSACTIONS,
    TransactionView,
    currencies,
    link_transfer,
    refuse_if_closed,
    view,
)
from carteira.application.limits import require_room
from carteira.domain.brokers import broker_in_file
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.bill_payments import looks_like_bill_payment
from carteira.domain.finance.text import normalize
from carteira.domain.finance.transfers import MAX_DAYS

# A fatura paga compras de até dois meses antes.
_PURCHASE_MONTHS = 2


@dataclass(frozen=True, slots=True)
class BillPayment:
    transaction: TransactionView
    card_ids: list[uuid.UUID]  # os cartões que podem ser, com compras no app
    card_id: uuid.UUID | None  # o que o app acha que é


def _is_card(account: FinanceAccountRow) -> bool:
    return account.kind == AccountKind.CREDIT_CARD.value


def _guess(text: str, cards: list[FinanceAccountRow]) -> uuid.UUID | None:
    if len(cards) == 1:
        return cards[0].id
    bank = broker_in_file(text)
    same = [
        c for c in cards if bank in {broker_in_file(c.institution or ""), broker_in_file(c.name)}
    ]
    return same[0].id if len(same) == 1 else None


def bill_payments(fin: Finance, month: YearMonth) -> list[BillPayment]:
    accounts = {a.id: a for a in fin.repo.accounts(fin.user_id)}
    cards = {key for key, a in accounts.items() if _is_card(a)}
    if not cards:
        return []
    lines = fin.repo.split_lines(fin.user_id)
    separated = {line.purchase_id for line in lines}
    bought = {
        row.account_id
        for row in fin.repo.transactions(
            fin.user_id,
            start=month.shift(-_PURCHASE_MONTHS).first_day(),
            end=month.last_day(),
            account_ids=cards,
        )
        # A separada do próprio pagamento já saiu dele: não prova que a fatura está no app.
        if row.amount < 0 and row.transfer_id is None and row.id not in separated
    }
    if not bought:
        return []
    categories = {c.id: c for c in fin.repo.categories(fin.user_id)}
    linked, money = dict(fin.repo.linked_amounts(fin.user_id)), currencies(fin)
    for line in lines:
        linked[line.payment_id] = linked.get(line.payment_id, Decimal(0)) - line.amount
    found = []
    for row in fin.repo.transactions(
        fin.user_id,
        start=month.first_day(),
        end=month.last_day(),
        account_ids=accounts.keys() - cards,
    ):
        category = categories.get(row.category_id) if row.category_id else None
        if (
            row.amount >= 0
            or row.transfer_id is not None
            or row.own_share is not None
            or linked.get(row.id)
            or (category is not None and category.is_neutral)
        ):
            continue
        text = normalize(fin.open(DESCRIPTION, row.description))
        if not looks_like_bill_payment(text, normalize(category.name) if category else ""):
            continue
        options = [accounts[key] for key in bought if money[key] == money[row.account_id]]
        if options:
            options.sort(key=lambda a: (a.name, str(a.id)))
            found.append(
                BillPayment(
                    view(fin, row, money[row.account_id]),
                    [a.id for a in options],
                    _guess(text, options),
                )
            )
    return found


def _other_side(
    fin: Finance, account: FinanceAccountRow, row: FinanceTransactionRow
) -> uuid.UUID | None:
    """O lado de lá, do mesmo valor, que o extrato da outra conta já trouxe: o mais perto do dia."""
    window = timedelta(days=MAX_DAYS)
    linked = fin.repo.linked_amounts(fin.user_id)
    same = [
        other
        for other in fin.repo.transactions(
            fin.user_id,
            account_id=account.id,
            start=row.posted_on - window,
            end=row.posted_on + window,
        )
        if other.amount == -row.amount
        and other.transfer_id is None
        and other.own_share is None
        and other.id not in linked
    ]
    same.sort(key=lambda other: (abs(other.posted_on - row.posted_on), str(other.id)))
    return same[0].id if same else None


def mark_bill_payment(fin: Finance, transaction_id: uuid.UUID, card_id: uuid.UUID) -> uuid.UUID:
    """O gasto vira pagamento da fatura. Devolve o grupo da transferência (dá para desfazer)."""
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    card = fin.repo.account(fin.user_id, card_id)
    if card is None or not _is_card(card):
        raise FinanceNotFoundError("Cartão não encontrado.")
    if row.amount >= 0:
        raise FinanceConflictError("Escolha uma saída de uma conta na mesma moeda do cartão.")
    return move_to_account(fin, transaction_id, card_id)


def move_to_account(fin: Finance, transaction_id: uuid.UUID, account_id: uuid.UUID) -> uuid.UUID:
    """O dinheiro só mudou de lugar: uma saída que foi para `account_id`, ou uma entrada que veio
    de lá. Liga no lado de lá, se ele já veio no extrato; senão, cria. Devolve o grupo."""
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    account = fin.repo.account(fin.user_id, account_id)
    mine = fin.repo.account(fin.user_id, row.account_id)
    if account is None or mine is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    money = currencies(fin)
    if account.id == mine.id or money[account.id] != money[mine.id]:
        raise FinanceConflictError("Escolha outra conta sua, na mesma moeda.")
    # Do cartão não sai dinheiro para uma conta: ele só recebe o pagamento da fatura.
    if _is_card(mine if row.amount < 0 else account):
        raise FinanceConflictError("Escolha uma saída de uma conta na mesma moeda do cartão.")
    if row.transfer_id is not None:
        raise FinanceConflictError("Este lançamento já é uma transferência.")
    for line in fin.repo.split_lines(fin.user_id):
        if line.payment_id == row.id:
            # As compras do cartão já contam: a separada não precisa mais sair do pagamento.
            fin.repo.delete_transaction(fin.user_id, line.id)
    other = _other_side(fin, account, row)
    if other is None:
        refuse_if_closed(fin, row.posted_on)
        require_room(fin.repo.count_transactions(fin.user_id), 1, MAX_TRANSACTIONS)
        if _is_card(account):
            text = f"Pagamento da fatura {account.name}"
        else:
            text = f"Transferência {'de' if row.amount < 0 else 'para'} {mine.name}"
        [other] = fin.repo.add_transactions(
            fin.user_id,
            None,
            [
                NewTransaction(
                    account_id=account.id,
                    posted_on=row.posted_on,
                    amount=-row.amount,
                    description=fin.seal(DESCRIPTION, text),
                    dedupe_key=fin.mac("finance-dedupe", f"manual|{uuid.uuid4()}"),
                    origin="manual",
                )
            ],
        )
    return link_transfer(fin, row.id, other)
