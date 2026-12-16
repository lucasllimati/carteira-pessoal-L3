"""Carteiras de uma pessoa (ADR 0009): sempre por `user_id`; carteira alheia = não achou."""

import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import String, cast, delete, func, select, union, update
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import (
    CorporateEventRow,
    HoldingRow,
    PortfolioRow,
    TradeRow,
)
from carteira.adapters.persistence.repositories import LedgerRepository


class PortfolioRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def lock_user(self, user_id: uuid.UUID) -> None:
        """O mesmo advisory lock das importações e exclusões do ledger: criar, apagar ou
        trocar a principal espera a importação em andamento da pessoa (e vice-versa)."""
        LedgerRepository(self._session, None).lock_user(user_id)

    def list_rows(self, user_id: uuid.UUID) -> Sequence[PortfolioRow]:
        """A principal primeiro; as outras na ordem em que foram criadas."""
        return self._session.scalars(
            select(PortfolioRow)
            .where(PortfolioRow.user_id == user_id)
            .order_by(PortfolioRow.is_main.desc(), PortfolioRow.created_at, PortfolioRow.id)
        ).all()

    def get(self, user_id: uuid.UUID, portfolio_id: uuid.UUID) -> PortfolioRow | None:
        return self._session.scalar(
            select(PortfolioRow).where(
                PortfolioRow.user_id == user_id, PortfolioRow.id == portfolio_id
            )
        )

    def main(self, user_id: uuid.UUID) -> PortfolioRow:
        """A principal (sempre existe: nasce com a pessoa e a migração 0010 a criou)."""
        row = self._session.scalar(
            select(PortfolioRow).where(PortfolioRow.user_id == user_id, PortfolioRow.is_main)
        )
        if row is None:  # pragma: no cover - invariante garantida pelo cadastro e pela 0010
            raise LookupError("main portfolio")
        return row

    def count(self, user_id: uuid.UUID) -> int:
        return (
            self._session.scalar(
                select(func.count())
                .select_from(PortfolioRow)
                .where(PortfolioRow.user_id == user_id)
            )
            or 0
        )

    def asset_counts(self, user_id: uuid.UUID) -> dict[uuid.UUID, int]:
        """Ativos de cada carteira, zero inclusive: tickers distintos (negócio ou evento) e
        investimentos por valor (renda fixa e outros)."""
        tickers = union(
            select(TradeRow.portfolio_id, TradeRow.ticker).where(TradeRow.user_id == user_id),
            select(CorporateEventRow.portfolio_id, CorporateEventRow.ticker).where(
                CorporateEventRow.user_id == user_id
            ),
            # Prefixo que nenhum ticker tem: um investimento nunca colide com um ticker.
            select(
                HoldingRow.portfolio_id, func.concat("holding:", cast(HoldingRow.id, String))
            ).where(HoldingRow.user_id == user_id),
        ).subquery()
        rows = self._session.execute(
            select(tickers.c.portfolio_id, func.count()).group_by(tickers.c.portfolio_id)
        ).all()
        counts: dict[uuid.UUID, int] = dict(rows)
        return {row.id: counts.get(row.id, 0) for row in self.list_rows(user_id)}

    def add(self, user_id: uuid.UUID, name: str, *, is_main: bool = False) -> PortfolioRow:
        row = PortfolioRow(user_id=user_id, name=name, is_main=is_main)
        self._session.add(row)
        self._session.flush()
        return row

    def rename(self, user_id: uuid.UUID, portfolio_id: uuid.UUID, name: str) -> bool:
        result = self._session.execute(
            update(PortfolioRow)
            .where(PortfolioRow.user_id == user_id, PortfolioRow.id == portfolio_id)
            .values(name=name, updated_at=func.now())
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def exterior_target(self, user_id: uuid.UUID, portfolio_id: uuid.UUID) -> Decimal | None:
        """Meta (%) da parte no exterior; `None` sem meta (ou carteira de outra pessoa)."""
        row = self.get(user_id, portfolio_id)
        return row.exterior_target_pct if row is not None else None

    def set_exterior_target(
        self, user_id: uuid.UUID, portfolio_id: uuid.UUID, target: Decimal | None
    ) -> bool:
        result = self._session.execute(
            update(PortfolioRow)
            .where(PortfolioRow.user_id == user_id, PortfolioRow.id == portfolio_id)
            .values(exterior_target_pct=target, updated_at=func.now())
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def make_main(self, user_id: uuid.UUID, portfolio_id: uuid.UUID) -> bool:
        """Troca a principal: desliga a atual e só depois liga a nova (mesma transação).

        Um UPDATE único não serve: índice único parcial não é adiável e o Postgres confere
        linha a linha; se a nova vier antes da antiga na varredura, veria duas principais
        e recusaria. Quem chama trava a pessoa antes (`lock_user`).
        """
        if self.get(user_id, portfolio_id) is None:
            return False
        self._session.execute(
            update(PortfolioRow)
            .where(
                PortfolioRow.user_id == user_id,
                PortfolioRow.is_main,
                PortfolioRow.id != portfolio_id,
            )
            .values(is_main=False, updated_at=func.now())
        )
        self._session.execute(
            update(PortfolioRow)
            .where(PortfolioRow.user_id == user_id, PortfolioRow.id == portfolio_id)
            .values(is_main=True, updated_at=func.now())
        )
        return True

    def delete(self, user_id: uuid.UUID, portfolio_id: uuid.UUID) -> bool:
        """Apaga a carteira e tudo dela (cascade); a principal nunca."""
        result = self._session.execute(
            delete(PortfolioRow).where(
                PortfolioRow.user_id == user_id,
                PortfolioRow.id == portfolio_id,
                PortfolioRow.is_main.is_(False),
            )
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult
