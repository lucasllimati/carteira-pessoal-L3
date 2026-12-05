"""Evolução do patrimônio em reais, mês a mês (só leitura, da pessoa da sessão)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.repositories import HoldingRepository, LedgerRepository
from carteira.api.deps import CurrentUserId, DbSession, Today, holdings, ledger, require_web_client
from carteira.api.report_gate import ReportBusyError, ReportGate, get_net_worth_gate
from carteira.application import net_worth as cases
from carteira.domain.errors import DomainError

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
    *,
    user_id: CurrentUserId,
    db: DbSession,
    repo: Ledger,
    held: Holdings,
    today: Today,
    gate: Annotated[ReportGate, Depends(get_net_worth_gate)],
) -> list[NetWorthPointOut]:
    try:
        with gate.slot(user_id):
            points = cases.load_net_worth(repo, held, FinanceRepository(db), user_id, today)
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "Ainda carregando o pedido anterior."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar o patrimônio com os dados salvos.",
        ) from None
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
