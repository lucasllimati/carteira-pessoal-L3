"""Evolução do patrimônio em reais, mês a mês (só leitura, da pessoa da sessão)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.repositories import HoldingRepository, LedgerRepository
from carteira.api.deps import CurrentUserId, DbSession, Today, holdings, ledger, require_web_client
from carteira.application import net_worth as cases

router = APIRouter(
    prefix="/net-worth", tags=["patrimônio"], dependencies=[Depends(require_web_client)]
)
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Holdings = Annotated[HoldingRepository, Depends(holdings)]


class NetWorthPointOut(BaseModel):
    month: str
    invested: str
    holdings: str
    accounts: str
    cards: str
    total: str


@router.get("/history")
def history(
    user_id: CurrentUserId, db: DbSession, repo: Ledger, held: Holdings, today: Today
) -> list[NetWorthPointOut]:
    points = cases.load_net_worth(repo, held, FinanceRepository(db), user_id, today)
    return [
        NetWorthPointOut(
            month=str(p.month),
            invested=f"{p.invested:.2f}",
            holdings=f"{p.holdings:.2f}",
            accounts=f"{p.accounts:.2f}",
            cards=f"{p.cards:.2f}",
            total=f"{p.total:.2f}",
        )
        for p in points
    ]
