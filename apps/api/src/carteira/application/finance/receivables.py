"""A receber: quem deve à pessoa, quanto e quando lembrar de cobrar.

Duas origens:

- **gasto dividido** (`own_share`): o valor é o que ainda falta voltar, derivado dos reembolsos
  ligados. O lembrete só guarda quem e quando; ligar a entrada ao gasto quita sozinho.
- **avulso:** dinheiro emprestado que não está num lançamento (em mãos, ou de antes do app). O
  valor é o que a pessoa digita, em reais, e ela diz quando recebeu. Pode repetir todo mês: ao
  receber, o lembrete vai para o mês seguinte.

- **Ligar ao lançamento de origem** (`link_expense`): o avulso vira a parte de quem deve naquele
  gasto, que deixa de contar como da pessoa; desligar devolve.
- **Lembrete:** repete toda semana a partir do dia, até a pessoa receber, adiar ou desistir.
- **Desistir:** no gasto dividido, a parte que não voltou passa a ser gasto da pessoa
  (`own_share`), e desfazer devolve. O avulso só sai da lista: não era gasto.
- **Parece que pagou:** uma entrada com o nome de quem deve vira sugestão
  (`domain/finance/payers.py`); a ligação só acontece com o OK da pessoa, que também pode
  escolher a entrada (`entries_to_link`).

Fora a desistência e a ligação ao gasto, nada aqui muda saldo, renda ou gasto. Quem deve, o
motivo e as observações ficam cifrados. O app não cobra ninguém: só lembra a pessoa.
"""

import re
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceReceivableRow, FinanceTransactionRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.categorize import recompute
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.reconciliation import (
    link_reimbursement,
    mark_own_money,
    share_expense,
    undecided_categories,
)
from carteira.application.finance.savings import own_money_category
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.application.limits import require_room
from carteira.core.backup import LOCAL_ZONE
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.payers import Credit, Owed, payments
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

WHO = "finance_receivables.who"
NOTE = "finance_receivables.note"
DETAILS = "finance_receivables.details"
# O lembrete pago fica guardado (diz de quem era), e a divisão de sempre cria vários por mês.
MAX_RECEIVABLES = 3000
MAX_WHO = 60
MAX_NOTE = 120
MAX_DETAILS = 500
_ENTRIES = 30
_RECENT = 10


@dataclass(frozen=True, slots=True)
class ReceivableInput:
    who: str
    note: str | None
    amount: Decimal | None  # só do avulso
    remind_on: date
    monthly: bool = False
    details: str | None = None
    lent_on: date | None = None  # só do avulso: no gasto, vale o dia dele
    due_on: date | None = None


@dataclass(frozen=True, slots=True)
class ReceivableView:
    id: uuid.UUID | None  # nulo: gasto dividido ainda sem lembrete
    who: str | None
    note: str | None
    amount: Decimal  # o que falta
    currency: Currency
    remind_on: date | None
    monthly: bool
    settled_on: date | None
    expense: TransactionView | None
    since: date  # desde quando a pessoa está sem esse dinheiro
    given_up_on: date | None = None
    payment: TransactionView | None = None  # a entrada que parece ser o pagamento
    details: str | None = None
    lent_on: date | None = None
    due_on: date | None = None
    income: TransactionView | None = None  # a entrada que quitou


@dataclass(frozen=True, slots=True)
class Receivables:
    open: list[ReceivableView]  # a cobrar antes em cima; sem lembrete no fim
    received: list[ReceivableView]  # os últimos avulsos recebidos
    given_up: list[ReceivableView]  # os do ano, do mais novo


def _missing(fin: Finance) -> dict[uuid.UUID, tuple[TransactionView, Decimal]]:
    """Os gastos divididos que ainda não voltaram inteiros, de todos os meses."""
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    found = {}
    for row in fin.repo.shared_expenses(fin.user_id):
        left = abs(row.amount + linked.get(row.id, Decimal(0))) - (row.own_share or Decimal(0))
        if left > 0:
            found[row.id] = (view(fin, row, money[row.account_id], linked), left)
    return found


def _by_person(
    rows: Sequence[FinanceReceivableRow], missing: Mapping[uuid.UUID, Decimal]
) -> tuple[dict[uuid.UUID, Decimal], dict[uuid.UUID, Decimal]]:
    """(lembrete → quanto a pessoa dele ainda deve, gasto → o que falta e é de ninguém).

    Quem tem parte marcada (`share`) vem antes; o lembrete sem parte fica com tudo o que resta.
    Se já voltou dinheiro sem dizer de quem, quem se cobra por último deve menos."""
    left = dict(missing)
    owed: dict[uuid.UUID, Decimal] = {}
    waiting = [r for r in rows if r.expense_id is not None and r.given_up_on is None]
    for row in sorted(waiting, key=lambda r: (r.share is None, r.remind_on, str(r.id))):
        if row.expense_id is None or (rest := left.get(row.expense_id, Decimal(0))) <= 0:
            continue  # já voltou, ou a divisão foi desfeita: não há o que cobrar
        owed[row.id] = rest if row.share is None else min(row.share, rest)
        left[row.expense_id] = rest - owed[row.id]
    return owed, {key: rest for key, rest in left.items() if rest > 0}


def _view(
    fin: Finance, row: FinanceReceivableRow, expense: TransactionView | None, amount: Decimal
) -> ReceivableView:
    return ReceivableView(
        id=row.id,
        who=fin.open(WHO, row.who),
        note=fin.open(NOTE, row.note) if row.note else None,
        amount=amount,
        currency=expense.amount.currency if expense else Currency.BRL,
        remind_on=row.remind_on,
        monthly=row.monthly,
        settled_on=row.settled_on,
        expense=expense,
        since=expense.posted_on if expense else _since(row),
        given_up_on=row.given_up_on,
        details=fin.open(DETAILS, row.details) if row.details else None,
        lent_on=row.lent_on,
        due_on=row.due_on,
    )


def _since(row: FinanceReceivableRow) -> date:
    """Avulso: o dia que a pessoa disse; sem ele, quando foi cadastrado, ou o dia de cobrar, se
    já tinha passado."""
    return row.lent_on or min(row.created_at.astimezone(LOCAL_ZONE).date(), row.remind_on)


def _received(fin: Finance, rows: Sequence[FinanceReceivableRow]) -> list[ReceivableView]:
    money = currencies(fin)
    incomes = {
        row.id: view(fin, row, money[row.account_id])
        for row in fin.repo.transactions_by_ids(
            fin.user_id, [row.income_id for row in rows if row.income_id]
        )
    }
    return [
        replace(
            _view(fin, row, None, row.amount or Decimal(0)),
            income=incomes.get(row.income_id) if row.income_id else None,
        )
        for row in rows
    ]


def _given_up(
    fin: Finance, rows: Sequence[FinanceReceivableRow], today: date
) -> list[ReceivableView]:
    mine = [row for row in rows if row.given_up_on and row.given_up_on.year == today.year]
    mine.sort(key=lambda row: row.given_up_on or date.min, reverse=True)
    money = currencies(fin)
    expenses = {
        row.id: view(fin, row, money[row.account_id])
        for row in fin.repo.transactions_by_ids(
            fin.user_id, [row.expense_id for row in mine if row.expense_id]
        )
    }
    return [
        _view(
            fin,
            row,
            expenses.get(row.expense_id) if row.expense_id else None,
            row.amount or Decimal(0),
        )
        for row in mine
    ]


def _with_payments(fin: Finance, waiting: list[ReceivableView]) -> list[ReceivableView]:
    """Liga cada devedor à entrada, ainda sem resposta, que tem o nome dele."""
    owed = [
        Owed(v.id, v.who, v.amount, v.since, partial=not v.monthly)
        for v in waiting
        if v.id is not None and v.who
    ]
    if not owed:
        return waiting
    undecided = [key for key, _ in fin.repo.undecided(fin.user_id, undecided_categories(fin))]
    money = currencies(fin)
    linked = fin.repo.linked_amounts(fin.user_id)
    rows = {
        row.id: row
        for row in fin.repo.transactions_by_ids(fin.user_id, undecided)
        if row.amount > 0
        and row.id not in linked
        and money[row.account_id] is Currency.BRL
        and row.posted_on >= min(o.since for o in owed)
    }
    found = payments(
        owed,
        [
            Credit(row.id, fin.open(DESCRIPTION, row.description), row.amount, row.posted_on)
            for row in rows.values()
        ],
    )
    return [
        replace(v, payment=view(fin, rows[found[v.id]], Currency.BRL))
        if v.id in found and v.currency is Currency.BRL
        else v
        for v in waiting
    ]


def list_receivables(fin: Finance, today: date) -> Receivables:
    missing = _missing(fin)
    waiting, received = [], []
    rows = fin.repo.receivables(fin.user_id)
    owed, loose = _by_person(rows, {key: left for key, (_, left) in missing.items()})
    for row in rows:
        if row.given_up_on is not None:
            continue
        if row.expense_id is not None:
            if row.id in owed:
                waiting.append(_view(fin, row, missing[row.expense_id][0], owed[row.id]))
        elif row.settled_on is None:
            waiting.append(_view(fin, row, None, row.amount or Decimal(0)))
        else:
            received.append(row)
    waiting += [
        ReceivableView(
            id=None,
            who=None,
            note=None,
            amount=left,
            currency=item.amount.currency,
            remind_on=None,
            monthly=False,
            settled_on=None,
            expense=item,
            since=item.posted_on,
        )
        for item, left in ((missing[key][0], left) for key, left in loose.items())
    ]
    waiting.sort(key=lambda v: (v.remind_on is None, v.remind_on or date.max))
    received.sort(key=lambda row: row.settled_on or date.min, reverse=True)
    return Receivables(
        _with_payments(fin, waiting),
        _received(fin, received[:_RECENT]),
        _given_up(fin, rows, today),
    )


def total_owed(fin: Finance) -> Decimal:
    """Tudo o que falta receber em reais, sem decifrar nada."""
    linked = fin.repo.linked_amounts(fin.user_id)
    money = currencies(fin)
    split = sum(
        (
            max(
                abs(row.amount + linked.get(row.id, Decimal(0))) - (row.own_share or Decimal(0)),
                Decimal(0),
            )
            for row in fin.repo.shared_expenses(fin.user_id)
            if money[row.account_id] is Currency.BRL
        ),
        Decimal(0),
    )
    loose = (
        row.amount or Decimal(0)
        for row in fin.repo.receivables(fin.user_id)
        if row.expense_id is None and row.settled_on is None and row.given_up_on is None
    )
    return sum(loose, split)


@dataclass(frozen=True, slots=True)
class Reminder:
    day: date  # o desta semana: 7 em 7 dias a partir do marcado
    items: tuple[tuple[str, Decimal, Currency, date], ...]  # quem, quanto, desde quando


def reminders(fin: Finance, today: date) -> list[Reminder]:
    """O que lembrar de cobrar nesta semana. Quem não recebeu, não adiou e não desistiu é
    lembrado de novo a cada 7 dias."""
    rows = [
        row
        for row in fin.repo.receivables(fin.user_id)
        if row.settled_on is None and row.given_up_on is None and row.remind_on <= today
    ]
    if not rows:
        return []
    missing = _missing(fin) if any(row.expense_id for row in rows) else {}
    owed, _ = _by_person(
        fin.repo.receivables(fin.user_id), {key: left for key, (_, left) in missing.items()}
    )
    days: dict[date, list[tuple[str, Decimal, Currency, date]]] = {}
    for row in rows:
        amount, currency = row.amount or Decimal(0), Currency.BRL
        if row.expense_id is not None:
            if row.id not in owed:
                continue
            amount, currency = owed[row.id], missing[row.expense_id][0].amount.currency
        day = today - timedelta(days=(today - row.remind_on).days % 7)
        days.setdefault(day, []).append((fin.open(WHO, row.who), amount, currency, row.remind_on))
    return [Reminder(day, tuple(items)) for day, items in sorted(days.items())]


def _text(raw: str | None, limit: int, label: str) -> str:
    text = " ".join((raw or "").split())
    if len(text) > limit:
        raise InvalidFinanceInputError(f"{label}: até {limit} caracteres.")
    return text


def _fill(fin: Finance, row: FinanceReceivableRow, data: ReceivableInput) -> None:
    who = _text(data.who, MAX_WHO, "Quem deve")
    if not who:
        raise InvalidFinanceInputError("Diga quem te deve.")
    note = _text(data.note, MAX_NOTE, "Motivo")
    if row.expense_id is None:
        if data.amount is None or data.amount <= 0:
            raise InvalidFinanceInputError("Diga quanto falta receber.")
        row.amount, row.monthly, row.lent_on = data.amount, data.monthly, data.lent_on
    else:
        row.monthly = False
    details = _text(data.details, MAX_DETAILS, "Observações")
    row.details = fin.seal(DETAILS, details) if details else None
    row.due_on = data.due_on
    row.who = fin.seal(WHO, who)
    row.note = fin.seal(NOTE, note) if note else None
    row.remind_on = data.remind_on


def _row(fin: Finance, receivable_id: uuid.UUID) -> FinanceReceivableRow:
    row = fin.repo.receivable(fin.user_id, receivable_id)
    if row is None:
        raise FinanceNotFoundError("Lembrete não encontrado.")
    return row


def create_receivable(
    fin: Finance,
    data: ReceivableInput,
    expense_id: uuid.UUID | None,
    origin_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """`expense_id`: lembrete do que falta de um gasto já dividido. `origin_id`: avulso já ligado
    ao gasto de que veio."""
    fin.repo.lock_user(fin.user_id)
    rows = fin.repo.receivables(fin.user_id)
    require_room(len(rows), 1, MAX_RECEIVABLES)
    if expense_id is not None:
        if fin.repo.transaction(fin.user_id, expense_id) is None:
            raise FinanceNotFoundError("Lançamento não encontrado.")
        same = [row for row in rows if row.expense_id == expense_id]
        missing = {key: left for key, (_, left) in _missing(fin).items() if key == expense_id}
        waiting = any(row.given_up_on is None for row in same)
        if waiting and expense_id not in _by_person(same, missing)[1]:
            raise FinanceConflictError("Este gasto já tem um lembrete.")
        if expense_id not in missing:
            raise FinanceConflictError("Não falta receber nada deste gasto.")
        if not waiting:
            # Dividiu de novo um gasto de que tinha desistido: vale o lembrete novo.
            for row in same:
                fin.repo.delete_receivable(row)
    row = FinanceReceivableRow(user_id=fin.user_id, expense_id=expense_id)
    _fill(fin, row, data)
    fin.repo.add_receivable(row)
    if origin_id is not None:
        link_expense(fin, row.id, origin_id)
    fin.audit.record(fin.user_id, "finance.receivable_created", "dinheiro a receber")
    return row.id


def update_receivable(fin: Finance, receivable_id: uuid.UUID, data: ReceivableInput) -> None:
    fin.repo.lock_user(fin.user_id)
    row = _row(fin, receivable_id)
    if row.given_up_on is not None:
        raise FinanceConflictError("Você desistiu deste. Desfaça antes.")
    _fill(fin, row, data)
    fin.audit.record(fin.user_id, "finance.receivable_updated", "dinheiro a receber")


def remind_all(fin: Finance, receivable_ids: Collection[uuid.UUID], remind_on: date) -> None:
    """O mesmo dia de cobrar em vários: todos ou nenhum."""
    fin.repo.lock_user(fin.user_id)
    rows = [_open_row(fin, key) for key in dict.fromkeys(receivable_ids)]
    for row in rows:
        row.remind_on = remind_on
    fin.audit.record(fin.user_id, "finance.receivable_updated", f"dia de cobrar: {len(rows)}")


def _open_row(fin: Finance, receivable_id: uuid.UUID) -> FinanceReceivableRow:
    row = _row(fin, receivable_id)
    if row.settled_on is not None:
        raise FinanceConflictError("Este já foi recebido.")
    if row.given_up_on is not None:
        raise FinanceConflictError("Você desistiu deste. Desfaça antes.")
    return row


def receive(
    fin: Finance, receivable_id: uuid.UUID, today: date, income_id: uuid.UUID | None = None
) -> None:
    """Recebeu. Com `income_id`, liga a entrada: no gasto dividido, vira reembolso; no avulso, a
    entrada fica fora da renda, e uma parte só diminui o que falta. O de todo mês passa para o
    mês seguinte."""
    fin.repo.lock_user(fin.user_id)
    row = _open_row(fin, receivable_id)
    if row.expense_id is not None:
        if income_id is None:
            raise FinanceConflictError(
                "Este vem de um gasto dividido: abra o gasto e ligue a entrada."
            )
        _receive_share(fin, row, row.expense_id, income_id)
        fin.audit.record(fin.user_id, "finance.receivable_received", "dinheiro recebido")
        return
    on = today
    if income_id is not None:
        income = fin.repo.transaction(fin.user_id, income_id)
        if income is None:
            raise FinanceNotFoundError("Lançamento não encontrado.")
        amount = row.amount or Decimal(0)
        if currencies(fin)[income.account_id] is not Currency.BRL or income.amount <= 0:
            raise FinanceConflictError("O pagamento precisa ser uma entrada em reais.")
        if income not in _free_incomes(fin, [income]):
            raise FinanceConflictError("Essa entrada já foi resolvida. Atualize a tela.")
        if income.amount > amount or (row.monthly and income.amount != amount):
            raise FinanceConflictError("O valor da entrada não bate com o que falta receber.")
        mark_own_money(fin, income.id)
        on = income.posted_on
        if income.amount < amount:
            row.amount = amount - income.amount
            fin.audit.record(fin.user_id, "finance.receivable_received", "parte recebida")
            return
    if row.monthly:
        following = YearMonth.from_date(row.remind_on).next()
        day = min(row.remind_on.day, following.last_day().day)
        row.remind_on = following.first_day().replace(day=day)
    else:
        row.settled_on, row.income_id = on, income_id
    fin.audit.record(fin.user_id, "finance.receivable_received", "dinheiro recebido")


def _free_incomes(
    fin: Finance, rows: Sequence[FinanceTransactionRow]
) -> list[FinanceTransactionRow]:
    """As entradas em reais que ainda não pagaram nada: sem ligação, fora de transferência e
    contando na renda (a que já é "da pessoa" pagou outra coisa)."""
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    neutral = {c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral}
    return [
        row
        for row in rows
        if row.amount > 0
        and row.transfer_id is None
        and row.id not in linked
        and row.category_id not in neutral
        and money[row.account_id] is Currency.BRL
    ]


def _nobodys(fin: Finance) -> dict[uuid.UUID, Decimal]:
    """O que falta de cada gasto dividido sem dizer com quem."""
    missing = {key: left for key, (_, left) in _missing(fin).items()}
    return _by_person(fin.repo.receivables(fin.user_id), missing)[1]


def _own_part(row: FinanceTransactionRow, linked: Mapping[uuid.UUID, Decimal]) -> Decimal:
    """Quanto do gasto ainda é da pessoa."""
    if row.own_share is not None:
        return row.own_share
    return max(-(row.amount + linked.get(row.id, Decimal(0))), Decimal(0))


def entries_to_link(
    fin: Finance, *, paid: bool, amount: Decimal, near: date, search: str
) -> list[TransactionView]:
    """Os lançamentos que cabem num avulso deste valor, dos mais perto do dia: a entrada que
    pagou (`paid`) ou o gasto que deu origem. A busca olha o texto e o valor."""
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    brl = {key for key, currency in money.items() if currency is Currency.BRL}
    rows = fin.repo.transactions(fin.user_id, account_ids=brl)
    nobodys = {} if paid else _nobodys(fin)
    fit = (
        [row for row in _free_incomes(fin, rows) if row.amount <= amount]
        if paid
        else [
            row
            for row in rows
            if row.amount < 0
            and row.transfer_id is None
            and _own_part(row, linked) + nobodys.get(row.id, Decimal(0)) >= amount
        ]
    )
    fit.sort(key=lambda row: abs((row.posted_on - near).days))
    wanted = normalize(search)
    digits = re.sub(r"\D", "", search) if re.fullmatch(r"[\d.,\s]+", search) else ""
    found = []
    for row in fit:
        item = view(fin, row, Currency.BRL, linked)
        text = normalize(f"{item.description} {item.title or ''}")
        value = f"{abs(row.amount):.2f}".replace(".", "")
        if wanted in text or (digits and value.startswith(digits)):
            found.append(item)
            if len(found) == _ENTRIES:
                break
    return found


def link_expense(fin: Finance, receivable_id: uuid.UUID, expense_id: uuid.UUID) -> None:
    """O avulso veio deste gasto: a parte de quem deve deixa de contar como gasto da pessoa, e o
    que falta passa a cair com as devoluções ligadas a ele."""
    fin.repo.lock_user(fin.user_id)
    row = _open_row(fin, receivable_id)
    if row.expense_id is not None:
        raise FinanceConflictError("Este já está ligado a um gasto.")
    if row.monthly:
        raise FinanceConflictError(
            "O que se repete todo mês não se liga a um gasto só. Desmarque a repetição antes."
        )
    expense = fin.repo.transaction(fin.user_id, expense_id)
    if expense is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if expense.amount >= 0 or currencies(fin)[expense.account_id] is not Currency.BRL:
        raise FinanceConflictError("Escolha um gasto em reais.")
    amount = row.amount or Decimal(0)
    own = _own_part(expense, fin.repo.linked_amounts(fin.user_id))
    # O que já estava dividido sem dizer com quem é desta dívida: não conta duas vezes.
    own -= max(amount - _nobodys(fin).get(expense_id, Decimal(0)), Decimal(0))
    if own < 0:
        raise FinanceConflictError("O valor a receber é maior que a sua parte neste gasto.")
    _settle_shares(fin, expense_id)
    share_expense(fin, expense_id, own)
    row.expense_id, row.share, row.amount, row.lent_on = expense_id, amount, None, None
    fin.audit.record(fin.user_id, "finance.receivable_updated", "ligado a um gasto")


def _settle_shares(fin: Finance, expense_id: uuid.UUID) -> None:
    """Antes de entrar mais alguém no gasto: cada um fica com o que ainda deve, e quem já pagou
    sai. Senão a parte nova seria cobrada de quem já pagou."""
    rows = [
        row
        for row in fin.repo.receivables(fin.user_id)
        if row.expense_id == expense_id and row.given_up_on is None
    ]
    left = {key: value for key, (_, value) in _missing(fin).items() if key == expense_id}
    owed, _ = _by_person(rows, left)
    for row in rows:
        if row.id in owed:
            row.share = owed[row.id]
        else:
            fin.repo.delete_receivable(row)


def unlink_expense(fin: Finance, receivable_id: uuid.UUID) -> None:
    """Volta a ser avulso, com o que ainda falta; a parte volta a contar como gasto da pessoa."""
    fin.repo.lock_user(fin.user_id)
    row = _open_row(fin, receivable_id)
    if row.expense_id is None:
        raise FinanceConflictError("Este não está ligado a um gasto.")
    expense = fin.repo.transaction(fin.user_id, row.expense_id)
    if expense is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if currencies(fin)[expense.account_id] is not Currency.BRL:
        raise FinanceConflictError("O gasto é em outra moeda: desfaça a divisão em Lançamentos.")
    amount = _owed_by(fin, row)
    _take_back(expense, amount)
    row.lent_on = expense.posted_on
    row.expense_id, row.share, row.amount = None, None, amount
    fin.audit.record(fin.user_id, "finance.receivable_updated", "desligado do gasto")


def _take_back(expense: FinanceTransactionRow, amount: Decimal) -> None:
    """A parte volta a ser da pessoa; inteira, é o gasto comum, sem divisão."""
    share = (expense.own_share or Decimal(0)) + amount
    expense.own_share = None if share >= -expense.amount else share


def _receive_share(
    fin: Finance, row: FinanceReceivableRow, expense_id: uuid.UUID, income_id: uuid.UUID
) -> None:
    """Liga a entrada ao gasto. Com várias pessoas, só até o que esta devia."""
    if row.share is None:
        link_reimbursement(fin, expense_id, income_id, None, fin.open(WHO, row.who))
        return
    income = fin.repo.transaction(fin.user_id, income_id)
    if income is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    amount = _owed_by(fin, row)
    left = abs(income.amount + fin.repo.linked_amounts(fin.user_id).get(income_id, Decimal(0)))
    value = min(amount, left)
    link_reimbursement(fin, expense_id, income_id, value, fin.open(WHO, row.who))
    if value < amount:
        row.share = amount - value
    else:
        fin.repo.delete_receivable(row)


def owed_now(
    fin: Finance, row: FinanceReceivableRow | None, expense_id: uuid.UUID | None
) -> Decimal:
    """Quanto falta deste lembrete ou, sem ele, do que ninguém assumiu no gasto dividido."""
    if row is not None:
        _open_row(fin, row.id)
        return _owed_by(fin, row) if row.expense_id else (row.amount or Decimal(0))
    if expense_id is None or (left := _nobodys(fin).get(expense_id)) is None:
        raise FinanceConflictError("Não falta receber nada deste gasto.")
    return left


def _owed_by(fin: Finance, row: FinanceReceivableRow) -> Decimal:
    owed, _ = _by_person(
        [r for r in fin.repo.receivables(fin.user_id) if r.expense_id == row.expense_id],
        {key: left for key, (_, left) in _missing(fin).items()},
    )
    if row.id not in owed:
        raise FinanceConflictError("Não falta receber nada deste gasto.")
    return owed[row.id]


@dataclass(frozen=True, slots=True)
class PersonShare:
    who: str
    amount: Decimal
    remind_on: date
    note: str | None = None


def people_of(fin: Finance, expense_id: uuid.UUID) -> list[PersonShare]:
    """Quem ainda deve uma parte deste gasto."""
    missing = _missing(fin).get(expense_id)
    if missing is None:
        return []
    rows = [r for r in fin.repo.receivables(fin.user_id) if r.expense_id == expense_id]
    owed, _ = _by_person(rows, {expense_id: missing[1]})
    return [
        PersonShare(
            fin.open(WHO, row.who),
            owed[row.id],
            row.remind_on,
            fin.open(NOTE, row.note) if row.note else None,
        )
        for row in rows
        if row.id in owed
    ]


def split_people(fin: Finance, expense_id: uuid.UUID, people: Sequence[PersonShare]) -> None:
    """Quanto cada pessoa ainda deve deste gasto; o resto é da pessoa da sessão. Troca a lista
    inteira; vazia, desfaz a divisão."""
    fin.repo.lock_user(fin.user_id)
    expense = fin.repo.transaction(fin.user_id, expense_id)
    if expense is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if not people:
        if expense.own_share is not None:
            share_expense(fin, expense_id, None)
    else:
        if any(p.amount <= 0 or p.amount != round(p.amount, 2) for p in people):
            raise InvalidFinanceInputError("Diga quanto cada pessoa deve, até 2 casas.")
        returned = fin.repo.linked_amounts(fin.user_id).get(expense_id, Decimal(0))
        own = -expense.amount - returned - sum(p.amount for p in people)
        if expense.amount < 0 and own < 0:
            raise InvalidFinanceInputError("As partes das pessoas passam do valor do gasto.")
        share_expense(fin, expense_id, own)
    old = [
        row
        for row in fin.repo.receivables(fin.user_id)
        if row.expense_id == expense_id and row.given_up_on is None
    ]
    # A divisão só fala de quem, quanto e quando: o resto do lembrete fica.
    kept = {fin.open(WHO, row.who).casefold(): (row.details, row.due_on) for row in old}
    for row in old:
        fin.repo.delete_receivable(row)
    require_room(len(fin.repo.receivables(fin.user_id)), len(people), MAX_RECEIVABLES)
    for person in people:
        row = FinanceReceivableRow(user_id=fin.user_id, expense_id=expense_id)
        _fill(fin, row, ReceivableInput(person.who, person.note, None, person.remind_on))
        row.share = person.amount
        row.details, row.due_on = kept.get(person.who.strip().casefold(), (None, None))
        fin.repo.add_receivable(row)


def give_up(fin: Finance, receivable_id: uuid.UUID, today: date) -> None:
    """Não vai voltar: sai da lista e dos lembretes. A parte de um gasto passa a ser da pessoa."""
    fin.repo.lock_user(fin.user_id)
    row = _open_row(fin, receivable_id)
    if row.expense_id is not None:
        amount = _owed_by(fin, row)
        expense = fin.repo.transaction(fin.user_id, row.expense_id)
        if expense is None:
            raise FinanceNotFoundError("Lançamento não encontrado.")
        _take_back(expense, amount)
        row.amount = amount
    row.given_up_on, row.monthly = today, False
    fin.audit.record(fin.user_id, "finance.receivable_given_up", "desistiu de receber")


def resume(fin: Finance, receivable_id: uuid.UUID) -> None:
    """Desfaz a desistência."""
    fin.repo.lock_user(fin.user_id)
    row = _row(fin, receivable_id)
    if row.given_up_on is None:
        raise FinanceConflictError("Este não está entre os que você desistiu.")
    if row.expense_id is not None:
        expense = fin.repo.transaction(fin.user_id, row.expense_id)
        amount = row.amount or Decimal(0)
        share = Decimal(0) if expense is None else (expense.own_share or -expense.amount) - amount
        if expense is None or share < 0:
            raise FinanceConflictError("A divisão deste gasto mudou: refaça em Lançamentos.")
        expense.own_share, row.amount = share, None
    row.given_up_on = None
    fin.audit.record(fin.user_id, "finance.receivable_updated", "dinheiro a receber")


def reopen(fin: Finance, receivable_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    row = _row(fin, receivable_id)
    income_id, row.settled_on, row.income_id = row.income_id, None, None
    income = fin.repo.transaction(fin.user_id, income_id) if income_id else None
    if income is not None and income.category_id == own_money_category(fin, "in"):
        # A entrada deixa de ter dono: volta às regras ou para "Para resolver".
        fin.repo.set_category(fin.user_id, [income.id], None, None)
        recompute(fin, [income])
    for credit in fin.repo.income_credits(fin.user_id):
        # O acerto usou só uma parte da entrada: ela volta a ser da entrada.
        if credit.receivable_id == row.id and credit.income_id == income_id:
            fin.repo.spend_income_credit(credit, credit.amount)
    fin.audit.record(fin.user_id, "finance.receivable_updated", "dinheiro a receber")


def delete_receivable(fin: Finance, receivable_id: uuid.UUID) -> None:
    fin.repo.delete_receivable(_row(fin, receivable_id))
    fin.audit.record(fin.user_id, "finance.receivable_deleted", "dinheiro a receber")
