"""Compra separada de um pagamento de fatura: um gasto só dela, sem contar duas vezes.

Quando só o pagamento da fatura está no app, ele é o gasto inteiro. Para uma compra dali ter
data, categoria e devolução próprias, ela vira um lançamento e, na mesma conta e no mesmo dia,
entra uma linha do mesmo valor ligada ao pagamento:

- **Totais:** o pagamento passa a contar o resto; a compra conta por ela. A soma não muda.
- **Saldo:** a compra e a linha se anulam; o banco já tinha descontado o pagamento.
- **Desfazer:** sem a compra, o pagamento ou a ligação, a linha some (a chave é em cascata).
"""

import uuid
from decimal import Decimal

from carteira.adapters.persistence.finance import NewTransaction
from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.context import (
    DESCRIPTION,
    TITLE,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.reconciliation import link_reimbursement
from carteira.application.finance.transactions import MAX_DESCRIPTION, MAX_TRANSACTIONS
from carteira.application.limits import require_room

_NAME = "Separada da fatura: "


def separate(fin: Finance, purchase: FinanceTransactionRow, payment_id: uuid.UUID) -> None:
    """A compra, recém-criada, sai de dentro do pagamento, que precisa ter valor livre."""
    payment = fin.repo.transaction(fin.user_id, payment_id)
    if payment is None:
        raise FinanceNotFoundError("Pagamento da fatura não encontrado.")
    if payment.amount >= 0 or payment.transfer_id is not None or payment.own_share is not None:
        raise FinanceConflictError(
            "Escolha uma saída que conta como gasto, sem divisão e sem transferência."
        )
    free = -payment.amount - fin.repo.linked_amounts(fin.user_id).get(payment.id, Decimal(0))
    if -purchase.amount > free:
        raise FinanceConflictError("A compra é maior do que sobra desse pagamento.")
    require_room(fin.repo.count_transactions(fin.user_id), 1, MAX_TRANSACTIONS)
    name = fin.open(TITLE, purchase.title) if purchase.title else None
    text = _NAME + (name or fin.open(DESCRIPTION, purchase.description))
    [line] = fin.repo.add_transactions(
        fin.user_id,
        None,
        [
            NewTransaction(
                account_id=purchase.account_id,
                posted_on=purchase.posted_on,
                amount=-purchase.amount,
                description=fin.seal(DESCRIPTION, text[:MAX_DESCRIPTION]),
                dedupe_key=fin.mac("finance-dedupe", f"manual|{uuid.uuid4()}"),
                origin="manual",
            )
        ],
    )
    fin.repo.update_transaction(
        fin.user_id, line, {"split_purchase_id": purchase.id, "split_payment_id": payment.id}
    )
    link_reimbursement(fin, payment.id, line, None)
    fin.audit.record(fin.user_id, "finance.purchase_separated", "compra separada da fatura")
