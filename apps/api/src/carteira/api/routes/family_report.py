"""Relatório do mês para a família (ADR 0047), só leitura e só somas.

- `GET /family/report?month=AAAA-MM`: o da própria pessoa, com a carteira em uso, para ler,
  imprimir ou guardar em PDF.
- `GET /shared/{id}/report?month=AAAA-MM`: o de quem compartilhou, só com `allow_report` no
  acesso (sem ela = 404). Contas, cartões, entradas e gastos só com `allow_finance` também.

Mostra o patrimônio no fim do mês e do mês anterior, os proventos do mês, as metas de
patrimônio e de renda passiva e, com a permissão, os totais de Finanças. `history` traz as
mesmas somas mês a mês, só dos meses que já dá para abrir um a um. Nada de códigos de
ativos, quantidades, nomes de contas, lançamentos ou descrições. O patrimônio é em reais: o que
está em dólar fica fora, e `has_dollars` manda a tela avisar.

As defesas são as de `shares.py`: anti-CSRF, `no-store`, uma leitura por pessoa de cada vez,
abertura gravada na auditoria do dono antes da leitura, tetos diários e últimos 12 meses.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.repositories import (
    AssetGroupRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    ReserveRepository,
)
from carteira.api.deps import (
    CurrentPortfolio,
    CurrentUserId,
    DbSession,
    Today,
    require_web_client,
    share_repositories,
)
from carteira.api.routes.income import build_overview
from carteira.api.routes.shares import (
    Factory,
    SharedFinanceOut,
    Viewer,
    finance_out,
    no_store,
    recent_month,
    shared_slot,
)
from carteira.application import shares as cases
from carteira.application.finance.summary import shared_flows, shared_month
from carteira.application.holdings import list_holdings
from carteira.application.net_worth import load_net_worth
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.money import Currency
from carteira.domain.net_worth import NetWorthPoint
from carteira.domain.sharing import MAX_FINANCE_MONTHS

router = APIRouter(
    tags=["visão da família"],
    dependencies=[Depends(require_web_client), Depends(no_store), Depends(shared_slot)],
)
Month = Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")]


class ReportWorthOut(BaseModel):
    month: str
    investments: str  # `stocks` + `holdings`
    stocks: str  # bolsa, pelo custo
    holdings: str  # renda fixa e outros, pelo último saldo
    accounts: str | None  # nulos sem a permissão de Finanças
    cards: str | None
    total: str


class ReportIncomeOut(BaseModel):
    currency: str
    amount: str


class ReportGoalOut(BaseModel):
    kind: str
    target: str
    target_month: str | None


class ReportMonthOut(BaseModel):
    """Um ponto da evolução: as mesmas somas que abrir aquele mês mostraria."""

    month: str
    worth: str | None
    income: str
    earned: str | None  # nulos sem a permissão de Finanças
    spent: str | None


class ReportOut(BaseModel):
    month: str
    portfolio_name: str | None  # nulos no relatório da própria pessoa
    owner_email: str | None
    worth: ReportWorthOut | None  # nulo antes de haver patrimônio
    previous: ReportWorthOut | None
    has_dollars: bool
    income: list[ReportIncomeOut]
    monthly_income: str  # média mensal de proventos em reais, hoje: a meta de renda se mede por ela
    goals: list[ReportGoalOut]
    finance: SharedFinanceOut | None
    history: list[ReportMonthOut]  # até o mês pedido, só dentro dos últimos 12 meses


@router.get("/family/report")
def own_report(
    user_id: CurrentUserId,
    portfolio_id: CurrentPortfolio,
    db: DbSession,
    today: Today,
    month: Month,
) -> ReportOut:
    return _build(db, user_id, portfolio_id, recent_month(month, today), today, finance=True)


@router.get("/shared/{share_id}/report")
def shared_report(
    share_id: uuid.UUID, user_id: Viewer, factory: Factory, today: Today, month: Month
) -> ReportOut:
    wanted = recent_month(month, today)
    try:
        # Primeiro registra e grava, como na carteira compartilhada.
        with transaction(factory) as session:
            cases.open_shared(
                share_repositories(session), user_id, share_id, datetime.now(UTC), report=True
            )
        with transaction(factory) as session:
            access = cases.check_access(share_repositories(session), user_id, share_id, report=True)
            found = _build(
                session,
                access.owner_id,
                access.portfolio_id,
                wanted,
                today,
                finance=access.allow_finance,
            )
    except cases.ShareNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except cases.TooManyViewsError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from None
    return found.model_copy(
        update={"portfolio_name": access.portfolio_name, "owner_email": access.owner_email}
    )


def _build(
    db: Session,
    owner: uuid.UUID,
    portfolio_id: uuid.UUID,
    month: YearMonth,
    today: date,
    *,
    finance: bool,
) -> ReportOut:
    """Sempre com os repositórios do dono, presos à carteira, e só leituras."""
    ledger = LedgerRepository(db, portfolio_id)
    held = HoldingRepository(db, portfolio_id)
    money = FinanceRepository(db)
    overview = build_overview(
        ledger, IncomeRepository(db, portfolio_id), AssetGroupRepository(db), owner, today
    )
    try:
        points = {p.month: p for p in load_net_worth(ledger, held, money, owner, today)}
        dollars = any(s.currency == Currency.USD.value for s in overview.summary) or any(
            view.currency is Currency.USD for view in list_holdings(held, owner)
        )
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar o relatório com os dados salvos.",
        ) from None
    if finance:
        dollars = dollars or any(
            row.currency == Currency.USD.value for row in money.accounts(owner)
        )
    return ReportOut(
        month=str(month),
        portfolio_name=None,
        owner_email=None,
        worth=_worth(points.get(month), finance=finance),
        previous=_worth(points.get(month.shift(-1)), finance=finance),
        has_dollars=dollars,
        income=[
            ReportIncomeOut(currency=item.currency, amount=item.amount)
            for item in overview.months
            if item.month == str(month)
        ],
        monthly_income=next(
            (s.monthly_average for s in overview.summary if s.currency == Currency.BRL.value),
            "0.00",
        ),
        goals=[
            ReportGoalOut(
                kind=row.kind,
                target=f"{row.target:.2f}",
                target_month=None if row.target_month is None else row.target_month.isoformat()[:7],
            )
            for row in ReserveRepository(db).financial_goals(owner)
        ],
        finance=finance_out(shared_month(money, owner, month)) if finance else None,
        history=_history(
            window(month, today),
            points,
            {m.month: m.amount for m in overview.months if m.currency == Currency.BRL.value},
            (money, owner) if finance else None,
        ),
    )


def window(month: YearMonth, today: date) -> list[YearMonth]:
    """Do mês mais antigo que dá para abrir (`recent_month`) até o pedido."""
    first = YearMonth.from_date(today).shift(1 - MAX_FINANCE_MONTHS)
    months = [first]
    while months[-1] < month:
        months.append(months[-1].shift(1))
    return months


def _history(
    months: list[YearMonth],
    points: dict[YearMonth, NetWorthPoint],
    income: dict[str, str],
    money: tuple[FinanceRepository, uuid.UUID] | None,
) -> list[ReportMonthOut]:
    flows = (
        {f.month: f for f in shared_flows(*money, months) if f.currency is Currency.BRL}
        if money
        else {}
    )
    found = []
    for month in months:
        worth = _worth(points.get(month), finance=money is not None)
        flow = flows.get(month)
        found.append(
            ReportMonthOut(
                month=str(month),
                worth=worth.total if worth else None,
                income=income.get(str(month), "0.00"),
                earned=f"{flow.income:.2f}" if flow else None,
                spent=f"{flow.expense:.2f}" if flow else None,
            )
        )
    return found


def _worth(point: NetWorthPoint | None, *, finance: bool) -> ReportWorthOut | None:
    if point is None:
        return None
    investments = point.invested + point.holdings
    return ReportWorthOut(
        month=str(point.month),
        investments=f"{investments:.2f}",
        stocks=f"{point.invested:.2f}",
        holdings=f"{point.holdings:.2f}",
        accounts=f"{point.accounts:.2f}" if finance else None,
        cards=f"{point.cards:.2f}" if finance else None,
        total=f"{point.total if finance else investments:.2f}",
    )
