"""Investimentos e o dinheiro no banco, mês a mês, em reais: proventos, aportes e DARF.

- O par é derivado (`domain/finance/investment_matches`); nada fica gravado como ligação. O OK da
  pessoa (`accept`) arruma o lançamento: categoria, nome (se não tinha) e conferido. O DARF em
  aberto fica pago com a data do lançamento.
- Valor e data nunca mudam, e a categoria que a pessoa escolheu à mão fica.
- Provento estimado também conta: o dinheiro no banco é a confirmação.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.adapters.persistence.repositories import (
    AssetRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    TaxRepository,
)
from carteira.application.darf_payments import payments_by_month, record_payment
from carteira.application.finance.accounts import create_category, ensure_categories
from carteira.application.finance.context import DESCRIPTION, Finance, FinanceConflictError
from carteira.application.finance.savings import own_money_category
from carteira.application.finance.transactions import (
    TransactionView,
    currencies,
    set_title,
    view,
)
from carteira.application.holdings import entries_until, list_holdings
from carteira.application.income import list_income
from carteira.application.tax import tax_report
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.categories import ADJUSTMENT_CATEGORY, CategoryKind
from carteira.domain.finance.investment_matches import (
    BankEntry,
    Payment,
    income_payment,
    match,
    match_incomes,
    to_broker,
)
from carteira.domain.finance.text import normalize
from carteira.domain.holdings import cash_moves
from carteira.domain.money import Currency
from carteira.domain.portfolio.history import money_in

_NEAR = timedelta(days=3)
_WINDOW = timedelta(days=10)
_ZERO = Decimal(0)
INCOME_CATEGORY = "Rendimentos"
TAX_CATEGORY = "Impostos e taxas"


@dataclass(frozen=True, slots=True)
class Sources:
    """De onde vêm os investimentos: `ledger`, `income` e `holdings` de todas as carteiras;
    `tax_ledger` da principal, como na tela de Imposto."""

    ledger: LedgerRepository
    income: IncomeRepository
    holdings: HoldingRepository
    tax_ledger: LedgerRepository
    assets: AssetRepository
    tax: TaxRepository


@dataclass(frozen=True, slots=True)
class IncomeMatch:
    ticker: str
    pay_date: date
    amount: Decimal
    estimated: bool
    entry: TransactionView | None


@dataclass(frozen=True, slots=True)
class DarfMatch:
    period: YearMonth
    amount: Decimal
    due_date: date | None
    paid_on: date | None
    entry: TransactionView | None


@dataclass(frozen=True, slots=True)
class InvestmentMatches:
    incomes: list[IncomeMatch]
    darfs: list[DarfMatch]
    invested: Decimal  # compras menos vendas e o que foi para a renda fixa, no mês
    sent: Decimal  # o que saiu do banco para guardar ou investir, menos o que voltou
    sent_entries: list[TransactionView]
    to_confirm: list[TransactionView]  # parecem ir para a corretora e ainda não dizem o que são


def _bank(fin: Finance, start: date, end: date) -> dict[uuid.UUID, FinanceTransactionRow]:
    money = currencies(fin)
    return {
        row.id: row
        for row in fin.repo.transactions(fin.user_id, start=start, end=end)
        if row.transfer_id is None and money[row.account_id] is Currency.BRL
    }


def _entries(fin: Finance, rows: Collection[FinanceTransactionRow]) -> list[BankEntry]:
    """Sem o texto: o par sai do valor e da data."""
    linked = fin.repo.linked_amounts(fin.user_id)
    return [BankEntry(r.id, "", r.amount, r.posted_on) for r in rows if r.id not in linked]


def _invested(fin: Finance, sources: Sources, month: YearMonth, today: date) -> Decimal:
    flows = [
        (flow.day, flow.amount.amount)
        for flow in money_in(sources.ledger.list_ledger(fin.user_id))
        if flow.amount.currency is Currency.BRL
    ]
    for item in list_holdings(sources.holdings, fin.user_id):
        if item.currency is Currency.BRL:
            flows += cash_moves(entries_until(item, today), item.currency)
    return sum(
        (amount for day, amount in flows if YearMonth.from_date(day) == month and day <= today),
        _ZERO,
    )


def _incomes(fin: Finance, sources: Sources, month: YearMonth) -> list[tuple[str, IncomeMatch]]:
    return [
        (
            str(item.id),
            IncomeMatch(
                item.event.ticker,
                item.event.pay_date,
                item.event.amount.amount,
                item.origin == "auto",
                None,
            ),
        )
        for item in list_income(sources.income, sources.ledger, fin.user_id)
        if item.event.amount.currency is Currency.BRL
        and YearMonth.from_date(item.event.pay_date) == month
    ]


def _darfs(
    fin: Finance, sources: Sources, month: YearMonth, today: date
) -> list[tuple[Payment, DarfMatch]]:
    """Os pagos no mês e os em aberto que vencem nele."""
    paid = payments_by_month(sources.tax, fin.user_id)
    found = [
        (
            Payment(str(p), -one.total, one.paid_on, one.paid_on - _NEAR, one.paid_on + _NEAR),
            DarfMatch(p, one.total, None, one.paid_on, None),
        )
        for p, one in paid.items()
        if YearMonth.from_date(one.paid_on) == month
    ]
    report = tax_report(sources.tax_ledger, sources.assets, sources.tax, fin.user_id)
    for item in report.months:
        if item.month in paid or item.due_date is None or item.darf.amount <= 0:
            continue
        if YearMonth.from_date(item.due_date) != month:
            continue
        start = item.month.next().first_day()
        wanted = Payment(str(item.month), -item.darf.amount, item.due_date, start, today)
        found.append((wanted, DarfMatch(item.month, item.darf.amount, item.due_date, None, None)))
    return found


def investment_matches(
    fin: Finance, sources: Sources, month: YearMonth, today: date
) -> InvestmentMatches:
    incomes = _incomes(fin, sources, month)
    darfs = _darfs(fin, sources, month, today)
    first, last = month.first_day(), month.last_day()
    # O DARF em atraso pode ter sido pago bem depois do mês em que venceu.
    end = max([last + _WINDOW, *(wanted.end for wanted, _ in darfs)])
    rows = _bank(fin, first - _WINDOW, end)
    free = _entries(fin, rows.values())
    received = match_incomes(
        [income_payment(key, one.amount, one.pay_date) for key, one in incomes],
        [entry for entry in free if entry.amount > 0],
    )
    paid = match([wanted for wanted, _ in darfs], [entry for entry in free if entry.amount < 0])

    def shown(row_id: uuid.UUID | None) -> TransactionView | None:
        return view(fin, rows[row_id], Currency.BRL) if row_id else None

    # Só lê: as categorias que faltam nascem no OK, não aqui.
    kept = {
        c.id
        for c in fin.repo.categories(fin.user_id)
        if c.is_neutral and c.name != ADJUSTMENT_CATEGORY
    }
    moved = [
        row for row in rows.values() if first <= row.posted_on <= last and row.category_id in kept
    ]
    taken = set(received.values()) | set(paid.values())
    unknown = [
        row
        for row in rows.values()
        if first <= row.posted_on <= last
        and row.amount < 0
        and row.category_id is None
        and row.id not in taken
        and to_broker(normalize(fin.open(DESCRIPTION, row.description)))
    ]
    return InvestmentMatches(
        incomes=[
            IncomeMatch(o.ticker, o.pay_date, o.amount, o.estimated, shown(received.get(key)))
            for key, o in sorted(incomes, key=lambda pair: (pair[1].pay_date, pair[1].ticker))
        ],
        darfs=[
            DarfMatch(o.period, o.amount, o.due_date, o.paid_on, shown(paid.get(wanted.key)))
            for wanted, o in darfs
        ],
        invested=_invested(fin, sources, month, today),
        sent=-sum((row.amount for row in moved), _ZERO),
        sent_entries=[view(fin, row, Currency.BRL) for row in moved],
        to_confirm=[view(fin, row, Currency.BRL) for row in unknown],
    )


def _category(fin: Finance, kind: CategoryKind, name: str) -> uuid.UUID:
    ensure_categories(fin)
    for row in fin.repo.categories(fin.user_id):
        if (row.kind, row.name) == (kind.value, name):
            return row.id
    return create_category(fin, kind, name)


def settle_row(
    fin: Finance, entry: TransactionView, category_id: uuid.UUID, title: str | None
) -> None:
    """Categoria (menos a escolhida à mão), nome se não tinha, e conferido."""
    row = fin.repo.transaction(fin.user_id, entry.id)
    if row is None or row.transfer_id is not None:
        raise FinanceConflictError("O lançamento mudou. Atualize a tela.")
    if row.category_id is None or row.category_source != "manual":
        fin.repo.set_category(fin.user_id, [row.id], category_id, "manual")
    if title and row.title is None:
        set_title(fin, row.id, title)
    row.reconciled = True


def accept(
    fin: Finance,
    sources: Sources,
    month: YearMonth,
    today: date,
    transaction_ids: Sequence[uuid.UUID],
) -> None:
    """Confirma pares que a tela mostrou. O par é achado de novo aqui: o que mudou é recusado."""
    fin.repo.lock_user(fin.user_id)
    found = investment_matches(fin, sources, month, today)
    wanted, done = set(transaction_ids), set()
    tickers: dict[uuid.UUID, list[str]] = {}
    views: dict[uuid.UUID, TransactionView] = {}
    for income in found.incomes:
        if income.entry is not None and income.entry.id in wanted:
            tickers.setdefault(income.entry.id, []).append(income.ticker)
            views[income.entry.id] = income.entry
    for key, names in tickers.items():
        some = ", ".join(dict.fromkeys(names))
        title = f"Proventos de {some}" if len(some) <= 50 else "Proventos"  # noqa: PLR2004
        settle_row(fin, views[key], _category(fin, CategoryKind.INCOME, INCOME_CATEGORY), title)
        done.add(key)
    for darf in found.darfs:
        if darf.entry is None or darf.entry.id not in wanted:
            continue
        category = _category(fin, CategoryKind.EXPENSE, TAX_CATEGORY)
        settle_row(fin, darf.entry, category, f"DARF de {darf.period.month:02d}/{darf.period.year}")
        if darf.paid_on is None:
            record_payment(
                sources.tax,
                fin.user_id,
                darf.period,
                paid_on=darf.entry.posted_on,
                principal=darf.amount,
                fine=_ZERO,
                interest=_ZERO,
                today=today,
            )
            fin.audit.record(fin.user_id, "tax.darf_paid", f"DARF de {darf.period} pago")
        done.add(darf.entry.id)
    for entry in found.to_confirm:
        if entry.id in wanted:
            settle_row(fin, entry, own_money_category(fin, "out"), None)
            done.add(entry.id)
    if done != wanted:
        raise FinanceConflictError("Um dos pares mudou. Atualize a tela e confira.")
    fin.audit.record(fin.user_id, "finance.investments_matched", f"{len(done)} lançamentos")
