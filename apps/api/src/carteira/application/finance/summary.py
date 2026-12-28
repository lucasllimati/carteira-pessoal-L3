"""Resumo do mês em Finanças: saldo das contas, gastos e receitas por categoria.

- Gasto de uma categoria = o que saiu menos o que voltou (estorno) nos lançamentos dela,
  pela data do lançamento. Transferência não conta.
- Sem categoria: o que saiu é gasto e o que entrou numa conta é receita (fora de
  transferência). O que entrou **num cartão** sem categoria nunca é receita: é estorno (que só
  abate o gasto com a categoria da compra) ou o pagamento da fatura ainda sem ligação. Fica fora
  das somas e aparece à parte (`card_credits`), para a pessoa dizer o que é. No saldo
  projetado, que é em caixa, ele abate o que saiu.
- Por moeda: real e dólar nunca se somam.
- Tendência: receitas e gastos (pelas mesmas regras) dos `TREND_MONTHS` meses até o
  escolhido, mês sem movimento zerado, para cada moeda das contas da pessoa. Sem "Para
  terceiros (a receber)" (decisão D1): o que se paga por alguém não é gasto seu, e a série
  é a base do gasto médio, da taxa de poupança e da reserva em meses. Somada no
  banco (`month_flows`): não carrega as linhas nem decifra nada. A janela não passa do
  primeiro mês do calendário (1900-01).
- Meses fechados (`closed`): os `AVERAGE_MONTHS` (12) meses antes do escolhido, pelas
  mesmas regras da tendência. É a base única do gasto médio, da taxa de poupança e da
  reserva em meses em todas as telas (revisão 2026-12-14). Mesma consulta da tendência.
  O mês em que pode faltar extrato continua na média e vai marcado em `incomplete` (D18).
- Calendário e gasto por categoria mês a mês: também sem "Para terceiros" (D1), pelo mesmo
  motivo; o cartão "Te devem" mostra esse valor.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.finance import FinanceRepository, MonthFlowSum
from carteira.adapters.persistence.models import FinanceAccountRow, FinanceCategoryRow
from carteira.application.finance.accounts import AccountView, list_accounts
from carteira.application.finance.context import Finance
from carteira.application.finance.transactions import count_transfer_suggestions
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.categories import OWED_CATEGORY, CategoryKind
from carteira.domain.finance.coverage import incomplete_months
from carteira.domain.finance.transfers import MAX_DAYS
from carteira.domain.finance.trends import (
    Comparison,
    DayTotal,
    LifestyleTrend,
    Rhythm,
    compare,
    last_closed,
    lifestyle,
    rhythm,
    window_start,
)
from carteira.domain.money import Currency

TREND_MONTHS = 6
AVERAGE_MONTHS = 12  # meses fechados do gasto médio (também na projeção do saldo)


@dataclass(frozen=True, slots=True)
class CategoryTotal:
    category_id: uuid.UUID | None  # None = sem categoria
    kind: CategoryKind
    currency: Currency
    total: Decimal  # positivo: gasto (saída líquida) ou receita (entrada líquida)
    count: int


@dataclass(frozen=True, slots=True)
class CardCredit:
    """O que entrou nos cartões sem categoria no mês: estorno ou pagamento sem ligação."""

    currency: Currency
    total: Decimal
    count: int


@dataclass(frozen=True, slots=True)
class MonthFlow:
    month: YearMonth
    currency: Currency
    income: Decimal
    expense: Decimal  # positivo: o que saiu menos os estornos


@dataclass(frozen=True, slots=True)
class IncompleteMonth:
    """Mês em que pode faltar extrato, e os nomes das contas."""

    month: YearMonth
    accounts: list[str]


@dataclass(frozen=True, slots=True)
class MonthSummary:
    month: YearMonth
    accounts: list[AccountView]
    totals: list[CategoryTotal]
    transfer_suggestions: int
    trend: list[MonthFlow]
    owed: Decimal  # o que ainda devem à pessoa, em reais (zero = nada)
    closed: list[MonthFlow]  # os 12 meses antes de `month` (base do gasto médio)
    card_credits: list[CardCredit]
    incomplete: list[IncompleteMonth]  # entre os fechados e `month`, se já fechou


@dataclass(frozen=True, slots=True)
class _Book:
    """As categorias e as contas da pessoa: o que decide como um valor entra nas somas."""

    kinds: dict[uuid.UUID, CategoryKind]
    neutral: frozenset[uuid.UUID]
    money: dict[uuid.UUID, Currency]
    cards: frozenset[uuid.UUID]

    @classmethod
    def of(
        cls, categories: Sequence[FinanceCategoryRow], accounts: Sequence[FinanceAccountRow]
    ) -> "_Book":
        return cls(
            kinds={row.id: CategoryKind(row.kind) for row in categories},
            neutral=frozenset(row.id for row in categories if row.is_neutral),
            money={row.id: Currency(row.currency) for row in accounts},
            cards=frozenset(
                row.id for row in accounts if row.kind == AccountKind.CREDIT_CARD.value
            ),
        )

    def kind(
        self, account_id: uuid.UUID, category_id: uuid.UUID | None, amount: Decimal
    ) -> CategoryKind | None:
        """Pela categoria; sem categoria, saída é gasto e entrada é receita, menos num
        cartão: ali a entrada é estorno ou pagamento da fatura, e não dá para saber qual
        (`None`: fora das somas)."""
        if category_id is not None:
            return self.kinds.get(category_id, CategoryKind.EXPENSE)
        if amount < 0:
            return CategoryKind.EXPENSE
        return None if account_id in self.cards else CategoryKind.INCOME


def _book(fin: Finance) -> _Book:
    return _Book.of(fin.repo.categories(fin.user_id), fin.repo.accounts(fin.user_id))


def _trend(
    sums: Iterable[MonthFlowSum],
    book: _Book,
    months: list[YearMonth],
    *,
    skip: uuid.UUID | None = None,
    unknown: CategoryKind | None = None,
) -> list[MonthFlow]:
    """`skip`: categoria deixada de fora (a de "Para terceiros", na série do resumo).
    `unknown`: onde entra o crédito de cartão sem categoria (padrão: em lugar nenhum)."""
    flows = {
        (month, currency): [Decimal(0), Decimal(0)]
        for currency in sorted(set(book.money.values()), key=lambda c: c.value)
        for month in months
    }
    for group in sums:
        if skip is not None and group.category_id == skip:
            continue
        kind = book.kind(group.account_id, group.category_id, group.total) or unknown
        key = (YearMonth(group.year, group.month), book.money[group.account_id])
        if kind is not None and key in flows:
            if kind is CategoryKind.INCOME:
                flows[key][0] += group.total
            else:
                flows[key][1] -= group.total
    return [
        MonthFlow(month, currency, income, expense)
        for (month, currency), (income, expense) in flows.items()
    ]


def _window(month: YearMonth, size: int = TREND_MONTHS) -> list[YearMonth]:
    """Os `size` meses até `month`, sem passar do primeiro mês do calendário."""
    first = YearMonth(1900, 1)
    index = month.year * 12 + month.month - 1
    available = index - (first.year * 12) + 1
    return [month.shift(offset) for offset in range(1 - min(size, available), 1)]


def category_totals(fin: Finance, month: YearMonth) -> list[CategoryTotal]:
    """Só os totais do mês por categoria, tipo e moeda (o orçamento usa só isto)."""
    return _totals(fin, month, _book(fin))[0]


def _totals(
    fin: Finance, month: YearMonth, book: _Book
) -> tuple[list[CategoryTotal], list[CardCredit]]:
    """Os totais do mês e, à parte, o que entrou nos cartões sem categoria."""
    sums: dict[tuple[uuid.UUID | None, CategoryKind | None, Currency], tuple[Decimal, int]] = {}
    # Sem o devolvido por inteiro e a entrada que só devolveu um gasto (valor zero).
    for account, category, amount in fin.repo.category_values(
        fin.user_id, start=month.first_day(), end=month.last_day()
    ):
        if category in book.neutral:
            continue
        kind = book.kind(account, category, amount)
        key = (category, kind, book.money[account])
        total, count = sums.get(key, (Decimal(0), 0))
        signed = -amount if kind is CategoryKind.EXPENSE else amount
        sums[key] = (total + signed, count + 1)
    totals = [
        CategoryTotal(category, kind, currency, total, count)
        for (category, kind, currency), (total, count) in sums.items()
        if kind is not None
    ]
    aside = [
        CardCredit(currency, total, count)
        for (_, kind, currency), (total, count) in sums.items()
        if kind is None
    ]
    return (
        sorted(totals, key=lambda t: (t.currency.value, t.kind.value, -t.total)),
        sorted(aside, key=lambda c: c.currency.value),
    )


def _owed_category(fin: Finance) -> uuid.UUID | None:
    """A categoria "Para terceiros", achada pelo nome padrão (renomeada, volta a ser um
    gasto comum)."""
    return next(
        (
            row.id
            for row in fin.repo.categories(fin.user_id)
            if row.name == OWED_CATEGORY and row.kind == CategoryKind.EXPENSE.value
        ),
        None,
    )


def _owed(fin: Finance, money: dict[uuid.UUID, Currency], wanted: uuid.UUID | None) -> Decimal:
    """Saldo de "Para terceiros" em todo o histórico, em reais: o que saiu menos o que
    voltou. Somado no banco. Devolveram a mais: zero. Sem a categoria, o cartão some."""
    if wanted is None:
        return Decimal(0)
    sums = fin.repo.month_flows(fin.user_id, start=date(1900, 1, 1), end=date(2099, 12, 31))
    total = sum(
        (
            -group.total
            for group in sums
            if group.category_id == wanted and money.get(group.account_id) is Currency.BRL
        ),
        Decimal(0),
    )
    return max(total, Decimal(0))


def missing_statements(
    fin: Finance, accounts: Sequence[AccountView], months: Iterable[YearMonth], today: date
) -> list[IncompleteMonth]:
    """Os meses fechados sem o extrato inteiro de alguma conta aberta (`coverage`)."""
    names = {a.id: a.name for a in accounts if not a.archived}
    informed = {a.id: a.bank_balance_date for a in accounts if not a.archived}
    found = incomplete_months(fin.repo.imported_months(fin.user_id), informed, months, today)
    return [IncompleteMonth(m, sorted(names[i] for i in ids)) for m, ids in found.items()]


def month_summary(fin: Finance, month: YearMonth, today: date) -> MonthSummary:
    # Sem `ensure`: um GET não grava as categorias padrão.
    book = _book(fin)
    months = _window(month, AVERAGE_MONTHS + 1)
    recent = set(_window(month))
    totals, card_credits = _totals(fin, month, book)
    window = timedelta(days=MAX_DAYS)
    pairs = count_transfer_suggestions(
        fin, start=month.first_day() - window, end=month.last_day() + window
    )
    flows = fin.repo.month_flows(fin.user_id, start=months[0].first_day(), end=month.last_day())
    owed_category = _owed_category(fin)
    every = _trend(flows, book, months, skip=owed_category)
    accounts = list_accounts(fin)
    return MonthSummary(
        month,
        accounts,
        totals,
        pairs,
        [f for f in every if f.month in recent],
        _owed(fin, book.money, owed_category),
        [f for f in every if f.month < month],
        card_credits,
        missing_statements(fin, accounts, months, today),
    )


@dataclass(frozen=True, slots=True)
class SharedCategory:
    name: str | None  # None = sem categoria
    kind: CategoryKind
    currency: Currency
    total: Decimal


@dataclass(frozen=True, slots=True)
class SharedBalance:
    currency: Currency
    cash: Decimal  # contas
    cards: Decimal  # cartões (negativo = a pagar)


@dataclass(frozen=True, slots=True)
class SharedMonth:
    """O que outra pessoa da família vê de Finanças (ADR 0026): só somas."""

    month: YearMonth
    balances: list[SharedBalance]
    flows: list[MonthFlow]  # o mês, uma linha por moeda
    categories: list[SharedCategory]


def shared_flows(
    repo: FinanceRepository, owner_id: uuid.UUID, months: list[YearMonth]
) -> list[MonthFlow]:
    """Entradas e gastos de cada mês seguido, pelas regras de `shared_month`."""
    rows = repo.categories(owner_id)
    owed = next(
        (r.id for r in rows if r.name == OWED_CATEGORY and r.kind == CategoryKind.EXPENSE.value),
        None,
    )
    sums = repo.month_flows(owner_id, start=months[0].first_day(), end=months[-1].last_day())
    return _trend(sums, _Book.of(rows, repo.accounts(owner_id)), months, skip=owed)


def shared_month(repo: FinanceRepository, owner_id: uuid.UUID, month: YearMonth) -> SharedMonth:
    """Totais do mês do dono, pelas mesmas regras do resumo dele.

    Recebe só o repositório, e não o `Finance`: sem a chave da pessoa, descrição e número
    de conta não têm como ser abertos aqui. Tudo é somado no banco, e "Para terceiros"
    fica de fora (D1).
    """
    rows, accounts = repo.categories(owner_id), repo.accounts(owner_id)
    book = _Book.of(rows, accounts)
    names = {row.id: row.name for row in rows}
    owed = next(
        (r.id for r in rows if r.name == OWED_CATEGORY and r.kind == CategoryKind.EXPENSE.value),
        None,
    )
    moved = repo.account_totals(owner_id)
    balances: dict[Currency, list[Decimal]] = {}
    for row in accounts:
        if not row.is_archived:
            pair = balances.setdefault(book.money[row.id], [Decimal(0), Decimal(0)])
            total = row.opening_balance + moved.get(row.id, (Decimal(0), 0))[0]
            pair[row.id in book.cards] += total
    flows = repo.month_flows(owner_id, start=month.first_day(), end=month.last_day())
    totals: dict[tuple[uuid.UUID | None, CategoryKind, Currency], Decimal] = {}
    for group in flows:
        if owed is not None and group.category_id == owed:
            continue
        kind = book.kind(group.account_id, group.category_id, group.total)
        if kind is None:  # crédito no cartão sem categoria: fora das somas, como no resumo
            continue
        key = (group.category_id, kind, book.money[group.account_id])
        signed = -group.total if kind is CategoryKind.EXPENSE else group.total
        totals[key] = totals.get(key, Decimal(0)) + signed
    return SharedMonth(
        month,
        [
            SharedBalance(currency, cash, cards)
            for currency, (cash, cards) in sorted(balances.items(), key=lambda b: b[0].value)
        ],
        _trend(flows, book, [month], skip=owed),
        sorted(
            (
                SharedCategory(names.get(category) if category else None, kind, currency, total)
                for (category, kind, currency), total in totals.items()
            ),
            key=lambda c: (c.currency.value, c.kind.value, -c.total, c.name or ""),
        ),
    )


def _cash_flows(fin: Finance, window: list[YearMonth], currency: Currency) -> list[MonthFlow]:
    """O que entrou e saiu em cada mês, em caixa: o que foi para categorias fora dos totais (e
    para "Para terceiros", que sai e volta pela conta) também mexeu no saldo. O crédito no
    cartão sem categoria abate o que saiu: um estorno devolve o gasto, e o pagamento sem
    ligação anula a saída da conta que pagou. Somado no banco, sem decifrar."""
    sums = fin.repo.month_flows(
        fin.user_id, start=window[0].first_day(), end=window[-1].last_day(), cash=True
    )
    flows = _trend(sums, _book(fin), window, unknown=CategoryKind.EXPENSE)
    return [f for f in flows if f.currency is currency]


def moved_in(fin: Finance, month: YearMonth, currency: Currency) -> tuple[Decimal, Decimal]:
    """Quanto já entrou e já saiu no mês, em caixa (pode sair negativo: mais estorno que
    gasto)."""
    entered = _cash_flows(fin, [month], currency)
    return (
        sum((f.income for f in entered), Decimal(0)),
        sum((f.expense for f in entered), Decimal(0)),
    )


def average_flow(
    fin: Finance, before: YearMonth, months: int, currency: Currency
) -> tuple[Decimal, Decimal, int] | None:
    """Para o saldo projetado: receita e gasto médios, em caixa, dos `months` meses fechados
    antes de `before`, contando só os meses com movimento (conta nova não puxa a média para
    baixo). None quando nenhum mês teve movimento."""
    window = [before.shift(-offset) for offset in range(months, 0, -1)]
    flows = [f for f in _cash_flows(fin, window, currency) if f.income != 0 or f.expense != 0]
    if not flows:
        return None
    count = len(flows)
    income = sum((f.income for f in flows), Decimal(0)) / count
    expense = sum((max(f.expense, Decimal(0)) for f in flows), Decimal(0)) / count
    cents = Decimal("0.01")
    return income.quantize(cents), expense.quantize(cents), count


HISTORY_MONTHS = 12


@dataclass(frozen=True, slots=True)
class CategoryMonths:
    category_id: uuid.UUID | None  # None = gasto sem categoria
    values: list[Decimal]  # gasto em cada mês de `months` (estorno maior que o gasto = 0)
    total: Decimal
    average: Decimal  # pelos meses da janela com algum gasto na pessoa


@dataclass(frozen=True, slots=True)
class SpendingHistory:
    months: list[YearMonth]
    rows: list[CategoryMonths]  # do maior gasto total para o menor


def spending_by_month(
    fin: Finance, months: Sequence[YearMonth]
) -> dict[uuid.UUID | None, list[Decimal]]:
    """Gasto por categoria (`None` = sem categoria) em cada mês de `months`, que são seguidos e
    em ordem. Em reais, sem as neutras nem "Para terceiros"; o estorno abate."""
    book = _book(fin)
    sums = fin.repo.month_flows(fin.user_id, start=months[0].first_day(), end=months[-1].last_day())
    owed = _owed_category(fin)
    index = {m: i for i, m in enumerate(months)}
    table: dict[uuid.UUID | None, list[Decimal]] = {}
    for group in sums:
        key = YearMonth(group.year, group.month)
        if book.money.get(group.account_id) is not Currency.BRL or key not in index:
            continue
        if owed is not None and group.category_id == owed:
            continue
        if book.kind(group.account_id, group.category_id, group.total) is not CategoryKind.EXPENSE:
            continue
        row = table.setdefault(group.category_id, [Decimal(0)] * len(months))
        row[index[key]] -= group.total
    return table


def spending_history(fin: Finance, month: YearMonth, today: date) -> SpendingHistory:
    """Gasto por categoria nos `HISTORY_MONTHS` meses até `month`, em reais, somado no
    banco (sem decifrar). A média usa só os meses fechados (o mês em curso, incompleto,
    puxaria para baixo) em que houve algum gasto, para uma conta nova não parecer gastar
    menos."""
    months = [month.shift(offset) for offset in range(1 - HISTORY_MONTHS, 1)]
    table = spending_by_month(fin, months)
    closed = [i for i, m in enumerate(months) if m < YearMonth.from_date(today)]
    active = sum(1 for i in closed if any(v[i] > 0 for v in table.values()))
    rows = []
    for category, values in table.items():
        clean = [max(v, Decimal(0)) for v in values]
        total = sum(clean, Decimal(0))
        if total <= 0:
            continue
        spent = sum((clean[i] for i in closed), Decimal(0))
        average = (spent / active).quantize(Decimal("0.01")) if active else Decimal(0)
        rows.append(CategoryMonths(category, clean, total, average))
    rows.sort(key=lambda r: (-r.total, str(r.category_id)))
    return SpendingHistory(months, rows)


@dataclass(frozen=True, slots=True)
class DayFlow:
    day: date
    income: Decimal
    expense: Decimal  # positivo: o que saiu menos os estornos


def _brl_days(fin: Finance, start: date, end: date) -> list[DayTotal]:
    """Os totais de cada dia por categoria, em reais, sem "Para terceiros". Somado no banco."""
    book = _book(fin)
    owed = _owed_category(fin)
    totals = []
    for group in fin.repo.day_flows(fin.user_id, start=start, end=end):
        if book.money.get(group.account_id) is not Currency.BRL:
            continue
        if owed is not None and group.category_id == owed:
            continue
        kind = book.kind(group.account_id, group.category_id, group.total)
        if kind is not None:
            amount = group.total if kind is CategoryKind.INCOME else -group.total
            totals.append(DayTotal(group.day, kind, group.category_id, amount))
    return totals


def brl_expense_days(fin: Finance, start: date, end: date) -> list[tuple[date, Decimal]]:
    """O gasto de cada dia e categoria, em reais (estorno negativo)."""
    return [
        (item.day, item.amount)
        for item in _brl_days(fin, start, end)
        if item.kind is CategoryKind.EXPENSE
    ]


def brl_details(
    fin: Finance, month: YearMonth, since: YearMonth | None = None
) -> list[tuple[uuid.UUID | None, uuid.UUID | None, Decimal]]:
    """O gasto do mês (ou de `since` até ele) por categoria e subcategoria, em reais, sem
    "Para terceiros"."""
    book = _book(fin)
    owed = _owed_category(fin)
    return [
        (category, subcategory, -total)
        for account, category, subcategory, total in fin.repo.expense_details(
            fin.user_id, start=(since or month).first_day(), end=month.last_day()
        )
        if book.money.get(account) is Currency.BRL
        and not (owed is not None and category == owed)
        and book.kind(account, category, total) is CategoryKind.EXPENSE
    ]


def subcategory_spending(
    fin: Finance, month: YearMonth, since: YearMonth
) -> list[tuple[uuid.UUID, uuid.UUID, Decimal]]:
    """(categoria, subcategoria, gasto) de `since` até `month`, do maior para o menor."""
    sums: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {}
    for category, subcategory, amount in brl_details(fin, month, since):
        if category is not None and subcategory is not None:
            key = (category, subcategory)
            sums[key] = sums.get(key, Decimal(0)) + amount
    # O estorno maior que o gasto não é "para onde foi o dinheiro".
    spent = [(*key, total) for key, total in sums.items() if total > 0]
    return sorted(spent, key=lambda row: (-row[2], str(row[1])))


def month_days(fin: Finance, month: YearMonth) -> list[DayFlow]:
    """Receitas e gastos de cada dia do mês com movimento, em reais (o calendário), sem
    "Para terceiros"."""
    days: dict[date, list[Decimal]] = {}
    for item in _brl_days(fin, month.first_day(), month.last_day()):
        slot = days.setdefault(item.day, [Decimal(0), Decimal(0)])
        slot[0 if item.kind is CategoryKind.INCOME else 1] += item.amount
    return [DayFlow(day, income, expense) for day, (income, expense) in sorted(days.items())]


@dataclass(frozen=True, slots=True)
class Trends:
    lifestyle: LifestyleTrend | None
    month: Comparison
    year: Comparison
    rhythm: Rhythm | None


def trends(fin: Finance, month: YearMonth, today: date) -> Trends:
    """Estilo de vida, ano contra ano e ritmo dos gastos (`domain/finance/trends.py`), em
    reais, com uma leitura só de até 25 meses, somada no banco (sem decifrar). Um mês que ainda
    não começou não tem o que comparar: vale o mês em curso."""
    month = min(month, YearMonth.from_date(today))
    totals = _brl_days(fin, window_start(month, today), month.last_day())
    last = last_closed(month, today)
    return Trends(
        lifestyle=lifestyle(totals, last),
        month=compare(totals, month.first_day(), month, today),
        year=compare(totals, date(month.year, 1, 1), month, today),
        rhythm=rhythm(totals, last),
    )
