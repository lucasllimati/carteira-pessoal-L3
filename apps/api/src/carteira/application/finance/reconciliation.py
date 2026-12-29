"""Para resolver: dizer o que é cada transação do mês, de qualquer conta ou cartão.

Uma entrada na conta é uma destas três coisas:

- **renda** (salário, pró-labore, lucros): recebe uma categoria de receita, a origem;
- **reembolso** de um gasto: liga-se ao gasto (`finance_reimbursements`), e os totais
  descontam o valor dos dois lados, no mês do gasto e no da entrada;
- **dinheiro da própria pessoa** que mudou de lugar (caixinha, `savings.py`): fora dos totais.

A saída é um gasto (com categoria), pode receber reembolsos ou foi guardada. Transferência entre
contas já está resolvida.

Os lançamentos continuam como vieram do banco; saldo da conta e projeção em caixa usam o
valor inteiro.
"""

import re
import uuid
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceReimbursementRow, FinanceTransactionRow
from carteira.application.finance.accounts import create_category
from carteira.application.finance.context import (
    DESCRIPTION,
    TITLE,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.savings import own_money_category
from carteira.application.finance.starter import fill_rows
from carteira.application.finance.summary import CategoryTotal, category_totals
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.categories import OWED_CATEGORY, REIMBURSED_CATEGORY, CategoryKind
from carteira.domain.finance.guess import KNOWN_NAMES, History, Source, by_word
from carteira.domain.finance.matching import (
    Reason,
    Side,
    Suggestion,
    SumSuggestion,
    distance,
    is_change,
    reason_for,
    suggest,
    suggest_sums,
)
from carteira.domain.finance.reimbursements import check_share, reimbursed_amount
from carteira.domain.finance.rules import strip_numbers
from carteira.domain.finance.savings import BOX_TEXTS, find_box
from carteira.domain.finance.text import normalize

MAX_REIMBURSEMENTS = 5000
# De onde saem as sugestões; à mão, a pessoa liga lançamentos de qualquer período.
WINDOW = timedelta(days=60)
MAX_MATCHES = 20
PAID_BY = "finance_reimbursements.who"
# Sem busca, só os mais perto da data são decifrados.
NEAREST = 200


@dataclass(frozen=True, slots=True)
class Reimbursement:
    id: uuid.UUID
    expense: TransactionView
    income: TransactionView
    amount: Decimal


@dataclass(frozen=True, slots=True)
class Receivable:
    """Gasto dividido que ainda não voltou inteiro."""

    expense: TransactionView
    missing: Decimal


@dataclass(frozen=True, slots=True)
class Guess:
    transaction_id: uuid.UUID
    kind: CategoryKind
    category_id: uuid.UUID | None  # nulo: a pessoa ainda não tem esta categoria
    name: str
    source: Source


@dataclass(frozen=True, slots=True)
class Reconciliation:
    totals: list[CategoryTotal]  # receitas e gastos do mês, já descontados
    transactions: list[TransactionView]  # todas as do mês, de todas as contas e cartões
    pending: list[uuid.UUID]  # as do mês que ainda não dizem o que são
    suggestions: list[tuple[Suggestion, TransactionView]]  # com o gasto sugerido
    # Entradas que juntas fecham um gasto: o gasto e as entradas.
    sums: list[tuple[TransactionView, list[uuid.UUID]]]
    guesses: list[Guess]  # a categoria que as sem categoria parecem ter
    reimbursements: list[Reimbursement]  # os que tocam o mês
    receivable: list[Receivable]  # de todos os meses, o que falta voltar
    other_months: list[tuple[YearMonth, int]]  # quantas faltam nos outros meses


@dataclass(frozen=True, slots=True)
class Matches:
    items: list[tuple[TransactionView, Reason | None]]
    more: bool  # há outros: a busca acha


def _left(row: FinanceTransactionRow, linked: Mapping[uuid.UUID, Decimal]) -> Decimal:
    return abs(row.amount + linked.get(row.id, Decimal(0)))


def undecided_categories(fin: Finance) -> set[uuid.UUID]:
    """ "Reembolsos" sem o gasto ligado ainda soma como receita: também espera conferência."""
    return {
        c.id
        for c in fin.repo.categories(fin.user_id)
        if c.name == REIMBURSED_CATEGORY
        and c.kind == CategoryKind.INCOME.value
        and not c.is_neutral
    }


def count_pending(fin: Finance, month: YearMonth) -> int:
    """Quantas do mês ainda não dizem o que são."""
    found = fin.repo.undecided(fin.user_id, undecided_categories(fin))
    return sum(1 for _, on in found if YearMonth.from_date(on) == month)


def _text(fin: Finance, row: FinanceTransactionRow) -> str:
    return strip_numbers(normalize(fin.open(DESCRIPTION, row.description)))


def _cards(fin: Finance) -> set[uuid.UUID]:
    kind = AccountKind.CREDIT_CARD.value
    return {a.id for a in fin.repo.accounts(fin.user_id) if a.kind == kind}


def _side(
    row: FinanceTransactionRow,
    text: str,
    linked: Mapping[uuid.UUID, Decimal],
    cards: Collection[uuid.UUID],
) -> Side:
    left = _left(row, linked)
    missing = Decimal(0) if row.own_share is None else max(left - row.own_share, Decimal(0))
    card = row.account_id if row.account_id in cards else None
    return Side(row.id, text, row.posted_on, left, missing, card)


def _habits(fin: Finance, links: Sequence[FinanceReimbursementRow]) -> set[tuple[str, str]]:
    """Os pares já ligados, dos mais novos: quem devolve e o que devolve."""
    recent = links[-NEAREST:]
    ids = {link.income_id for link in recent} | {link.expense_id for link in recent}
    texts = {row.id: _text(fin, row) for row in fin.repo.transactions_by_ids(fin.user_id, ids)}
    return {
        (texts[link.income_id], texts[link.expense_id])
        for link in recent
        if link.income_id in texts and link.expense_id in texts
    }


def _open_side(
    rows: Iterable[FinanceTransactionRow],
    linked: Mapping[uuid.UUID, Decimal],
    neutral: set[uuid.UUID],
) -> list[FinanceTransactionRow]:
    """Os que ainda podem entrar num reembolso."""
    return [
        row
        for row in rows
        if row.transfer_id is None and row.category_id not in neutral and _left(row, linked) > 0
    ]


def _suggestions(
    fin: Finance,
    rows: Sequence[FinanceTransactionRow],
    pending: set[uuid.UUID],
    linked: Mapping[uuid.UUID, Decimal],
    links: Sequence[FinanceReimbursementRow],
) -> tuple[list[Suggestion], list[SumSuggestion]]:
    """Para as entradas por resolver: a que fecha um gasto e, das que sobram, as que o fecham
    juntas. Caixinha fica fora: tem o cartão dela."""
    money, cards = currencies(fin), _cards(fin)
    incomes: list[tuple[FinanceTransactionRow, Side]] = []
    expenses: list[tuple[FinanceTransactionRow, Side]] = []
    for row in rows:
        if row.amount > 0 and row.id not in pending:
            continue
        text = _text(fin, row)
        if find_box(BOX_TEXTS, text, row.amount) is None:
            (incomes if row.amount > 0 else expenses).append((row, _side(row, text, linked, cards)))
    if not incomes:
        return [], []
    habits = _habits(fin, links)
    found: list[Suggestion] = []
    sums: list[SumSuggestion] = []
    for currency in {money[row.account_id] for row, _ in incomes}:
        ours = [side for row, side in incomes if money[row.account_id] is currency]
        theirs = [side for row, side in expenses if money[row.account_id] is currency]
        singles = suggest(ours, theirs, habits)
        found += singles
        alone = {s.income_id for s in singles}
        taken = {s.expense_id for s in singles}
        sums += suggest_sums(
            [side for side in ours if side.id not in alone],
            [side for side in theirs if side.id not in taken],
        )
    return found, sums


def _key(name: str) -> str:
    """ "Seguro" e "Seguros" são a mesma categoria para uma sugestão."""
    return normalize(name).removesuffix("S")


def _guesses(
    fin: Finance, rows: Sequence[FinanceTransactionRow], pending: Collection[uuid.UUID]
) -> list[Guess]:
    """Pelo costume nas linhas dadas (as mais antigas antes) ou pela palavra do nome."""
    categories = {c.id: c for c in fin.repo.categories(fin.user_id)}
    by_name = {(CategoryKind(c.kind), _key(c.name)): c for c in categories.values()}
    skip = undecided_categories(fin)
    texts = {row.id: normalize(fin.open(DESCRIPTION, row.description)) for row in rows}
    history = History(
        (strip_numbers(texts[row.id]), row.amount, row.category_id)
        for row in sorted(rows, key=lambda r: r.posted_on)
        if row.category_id is not None and row.category_id not in skip
    )
    cards = _cards(fin)
    found = []
    for row in rows:
        if row.id not in pending or row.category_id is not None:
            continue
        text = texts[row.id]
        usual = history.pick(strip_numbers(text), row.amount)
        if usual is not None:
            known = categories[usual]
            found.append(Guess(row.id, CategoryKind(known.kind), usual, known.name, "history"))
            continue
        # No cartão, o que entra é estorno ou pagamento: a palavra não diz qual.
        if row.amount > 0 and row.account_id in cards:
            continue
        if (name := by_word(text, row.amount)) is not None:
            kind = CategoryKind.EXPENSE if row.amount < 0 else CategoryKind.INCOME
            mine = by_name.get((kind, _key(name)))
            if mine is not None and mine.is_neutral:
                continue
            known_id, label = (mine.id, mine.name) if mine else (None, name)
            found.append(Guess(row.id, kind, known_id, label, "word"))
    return found


def accept_guesses(fin: Finance, items: Sequence[tuple[uuid.UUID, CategoryKind, str]]) -> None:
    """Dá a cada lançamento a categoria sugerida. A que falta é criada, só se é das que o app
    conhece (`domain/finance/guess.KNOWN_NAMES`)."""
    fin.repo.lock_user(fin.user_id)
    rows = {row.id: row for row in fin.repo.transactions_by_ids(fin.user_id, {i[0] for i in items})}
    groups: dict[tuple[CategoryKind, str], list[uuid.UUID]] = {}
    for key, kind, name in items:
        row = rows.get(key)
        if row is None:
            raise FinanceNotFoundError("Lançamento não encontrado.")
        if row.transfer_id is not None or row.category_id is not None:
            raise FinanceConflictError("Um dos lançamentos já foi resolvido. Atualize a tela.")
        groups.setdefault((kind, name), []).append(key)
    have = {(CategoryKind(c.kind), c.name): c.id for c in fin.repo.categories(fin.user_id)}
    for (kind, name), keys in groups.items():
        target = have.get((kind, name))
        if target is None:
            if (kind, name) not in KNOWN_NAMES:
                raise FinanceNotFoundError("Categoria não encontrada.")
            target = create_category(fin, kind, name)
        fin.repo.set_category(fin.user_id, keys, target, "manual")
    fill_rows(fin, rows.values())
    fin.audit.record(fin.user_id, "finance.guesses_accepted", f"{len(rows)} lançamentos")


def reconciliation(fin: Finance, month: YearMonth) -> Reconciliation:
    first, last = month.first_day(), month.last_day()
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    neutral = {c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral}
    links = fin.repo.reimbursements(fin.user_id)
    rows = {
        row.id: row
        for row in fin.repo.transactions(fin.user_id, start=first - WINDOW, end=last + WINDOW)
    }

    def shown(row: FinanceTransactionRow) -> TransactionView:
        return view(fin, row, money[row.account_id], linked)

    in_month = [row for row in rows.values() if first <= row.posted_on <= last]
    undecided = fin.repo.undecided(fin.user_id, undecided_categories(fin))
    waiting = {key for key, on in undecided if first <= on <= last}
    others = Counter(YearMonth.from_date(on) for key, on in undecided if key not in waiting)
    found = []
    for link in links:
        if link.expense_id not in rows and link.income_id not in rows:
            continue
        expense = rows.get(link.expense_id) or fin.repo.transaction(fin.user_id, link.expense_id)
        income = rows.get(link.income_id) or fin.repo.transaction(fin.user_id, link.income_id)
        if expense is None or income is None:
            continue
        if first <= expense.posted_on <= last or first <= income.posted_on <= last:
            found.append(Reimbursement(link.id, shown(expense), shown(income), link.amount))
    near = _open_side(rows.values(), linked, neutral)
    suggestions, sums = _suggestions(fin, near, waiting, linked, links)
    return Reconciliation(
        totals=category_totals(fin, month),
        transactions=[shown(row) for row in in_month],
        pending=[row.id for row in in_month if row.id in waiting],
        suggestions=[(s, shown(rows[s.expense_id])) for s in suggestions],
        sums=[(shown(rows[s.expense_id]), list(s.income_ids)) for s in sums],
        guesses=_guesses(fin, list(rows.values()), waiting),
        reimbursements=found,
        receivable=[
            Receivable(shown(row), missing)
            for row in fin.repo.shared_expenses(fin.user_id)
            if (missing := _left(row, linked) - (row.own_share or Decimal(0))) > 0
        ],
        other_months=sorted(others.items()),
    )


def matches(fin: Finance, transaction_id: uuid.UUID, search: str) -> Matches:
    """O outro lado de um reembolso, de qualquer período: os gastos que uma entrada pode
    devolver ou as entradas que podem devolver um gasto. A busca olha o texto e o valor."""
    item = _pick(fin, transaction_id)
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    neutral = {c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral}
    accounts = {key for key, currency in money.items() if currency is money[item.account_id]}
    is_income = item.amount > 0
    links = fin.repo.reimbursements(fin.user_id)
    already = {
        link.expense_id if is_income else link.income_id
        for link in links
        if item.id in {link.expense_id, link.income_id}
    }
    rows = [
        row
        for row in _open_side(
            fin.repo.transactions(fin.user_id, account_ids=accounts), linked, neutral
        )
        if (row.amount < 0) == is_income and row.id not in already
    ]

    # A data de referência, se houver, é a de quando aconteceu de verdade.
    day = item.reference_on or item.posted_on

    def gap(row: FinanceTransactionRow) -> tuple[int, bool]:
        return distance(day, row.posted_on) if is_income else distance(row.posted_on, day)

    rows.sort(key=gap)
    wanted = normalize(search)
    # Só números: compara com o começo do valor, com ou sem os centavos.
    digits = re.sub(r"\D", "", search) if re.fullmatch(r"[\d.,\s]+", search) else ""
    considered = rows if wanted else rows[:NEAREST]
    habits = _habits(fin, links)
    cards = _cards(fin)
    mine = _side(item, _text(fin, item), linked, cards)
    found = []
    for row in considered:
        full = normalize(fin.open(DESCRIPTION, row.description))
        value = f"{abs(row.amount):.2f}".replace(".", "")
        title = normalize(fin.open(TITLE, row.title)) if row.title else ""
        by_text = wanted in full or wanted in title
        if wanted and not by_text and not (digits and value.startswith(digits)):
            continue
        other = _side(row, strip_numbers(full), linked, cards)
        reason = reason_for(mine, other, habits) if is_income else reason_for(other, mine, habits)
        found.append((row, reason))
    found.sort(key=lambda pair: pair[1] is None)
    return Matches(
        [
            (view(fin, row, money[row.account_id], linked), reason)
            for row, reason in found[:MAX_MATCHES]
        ],
        len(found) > MAX_MATCHES or len(considered) < len(rows),
    )


def _pick(fin: Finance, transaction_id: uuid.UUID) -> FinanceTransactionRow:
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if row.transfer_id is not None:
        raise FinanceConflictError("Um dos lançamentos é de uma transferência: desfaça-a antes.")
    return row


def link_reimbursement(
    fin: Finance,
    expense_id: uuid.UUID,
    income_id: uuid.UUID,
    amount: Decimal | None,
    who: str | None = None,
) -> uuid.UUID:
    """Liga uma entrada ao gasto que ela devolve; `who`: quem pagou. A mesma dupla duas vezes:
    recusa."""
    fin.repo.lock_user(fin.user_id)
    expense, income = _pick(fin, expense_id), _pick(fin, income_id)
    if expense.amount >= 0 or income.amount <= 0:
        raise FinanceConflictError("O reembolso liga uma entrada a um gasto.")
    money = currencies(fin)
    if money[expense.account_id] is not money[income.account_id]:
        raise FinanceConflictError("O gasto e o reembolso precisam ser da mesma moeda.")
    links = fin.repo.reimbursements(fin.user_id)
    if any(r.expense_id == expense_id and r.income_id == income_id for r in links):
        raise FinanceConflictError("Esses dois lançamentos já estão ligados.")
    require_room(len(links), 1, MAX_REIMBURSEMENTS)
    linked = fin.repo.linked_amounts(fin.user_id)
    left = _left(income, linked)
    value = reimbursed_amount(_left(expense, linked), left, amount)
    row = fin.repo.add_reimbursement(
        FinanceReimbursementRow(
            user_id=fin.user_id,
            expense_id=expense_id,
            income_id=income_id,
            amount=value,
            who=fin.seal(PAID_BY, who) if who else None,
        )
    )
    change = left - value
    if income.category_id is None and change > 0 and is_change(income.amount, change):
        # O troco fica em "Reembolsos", para não virar uma entrada sem origem.
        home = next(iter(undecided_categories(fin)), None)
        if home is not None:
            fin.repo.set_category(fin.user_id, [income.id], home, "manual")
    fin.audit.record(fin.user_id, "finance.reimbursement_linked", "reembolso ligado ao gasto")
    return row.id


def link_several(fin: Finance, expense_id: uuid.UUID, income_ids: Collection[uuid.UUID]) -> None:
    """Várias entradas que devolvem o mesmo gasto: todas ou nenhuma."""
    fin.repo.lock_user(fin.user_id)
    for income_id in dict.fromkeys(income_ids):
        link_reimbursement(fin, expense_id, income_id, None)


def unlink_reimbursement(fin: Finance, reimbursement_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    links = {link.id: link.income_id for link in fin.repo.reimbursements(fin.user_id)}
    income = links.get(reimbursement_id)
    if income in {line.id for line in fin.repo.split_lines(fin.user_id)}:
        assert income is not None  # noqa: S101 - está no conjunto
        # Compra separada da fatura: sem a ligação, a linha que a compensa viraria renda.
        fin.repo.delete_transaction(fin.user_id, income)
    elif not fin.repo.delete_reimbursement(fin.user_id, reimbursement_id):
        raise FinanceNotFoundError("Reembolso não encontrado.")
    fin.audit.record(fin.user_id, "finance.reimbursement_unlinked", "reembolso desfeito")


def share_expense(fin: Finance, transaction_id: uuid.UUID, own_share: Decimal | None) -> None:
    """Dividi com alguém: só `own_share` conta como gasto, desde já. Nulo desfaz."""
    fin.repo.lock_user(fin.user_id)
    row = _pick(fin, transaction_id)
    if own_share is not None:
        if row.amount >= 0:
            raise FinanceConflictError("Só um gasto pode ser dividido.")
        check_share(-row.amount, own_share)
        if any(
            c.id == row.category_id and c.name == OWED_CATEGORY
            for c in fin.repo.categories(fin.user_id)
        ):
            raise FinanceConflictError(
                f'O gasto está em "{OWED_CATEGORY}", que já é todo de outra pessoa. '
                "Mude a categoria antes de dividir."
            )
    row.own_share = own_share
    fin.audit.record(fin.user_id, "finance.expense_shared", "divisão de um gasto")


def mark_own_money(fin: Finance, transaction_id: uuid.UUID) -> None:
    """É dinheiro da pessoa que mudou de lugar: fora dos totais, só este lançamento."""
    fin.repo.lock_user(fin.user_id)
    row = _pick(fin, transaction_id)
    category = own_money_category(fin, "in" if row.amount > 0 else "out")
    fin.repo.set_parts(fin.user_id, row.id, [])
    fin.repo.set_category(fin.user_id, [row.id], category, "manual")
    fin.audit.record(fin.user_id, "finance.savings_left_out", "caixinha fora dos totais")
