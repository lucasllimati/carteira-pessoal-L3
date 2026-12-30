"""Metas, plano de aporte, limites, lembretes e reserva."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    case,
    delete,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import (
    AllocationTargetRow,
    AssetGoalRow,
    ConcentrationLimitRow,
    ContributionPlanRow,
    CustomClassRow,
    CustomClassTargetRow,
    DollarConversionRow,
    FinanceAccountRow,
    FinanceCategoryRow,
    FinancialGoalRow,
    HoldingRow,
    ObjectiveRow,
    RebalanceReminderRow,
    ReserveGoalRow,
    SimulatorScenarioRow,
)
from carteira.adapters.persistence.repositories.base import _PortfolioScoped


class AssetGoalRepository(_PortfolioScoped):
    """Metas por ativo da carteira (uma linha por etapa)."""

    def list_rows(self, user_id: uuid.UUID) -> Sequence[AssetGoalRow]:
        return self._session.scalars(
            select(AssetGoalRow)
            .where(self._owned(AssetGoalRow, user_id))
            .order_by(AssetGoalRow.ticker, AssetGoalRow.portfolio_id, AssetGoalRow.target)
        ).all()

    def replace(
        self,
        user_id: uuid.UUID,
        ticker: str,
        *,
        currency: str,
        kind: str,
        steps: Sequence[Decimal],
    ) -> None:
        """Troca todas as etapas do ativo (dentro da transação da requisição); vazio apaga."""
        self._session.execute(
            delete(AssetGoalRow).where(
                self._owned(AssetGoalRow, user_id), AssetGoalRow.ticker == ticker
            )
        )
        self._session.add_all(
            AssetGoalRow(
                user_id=user_id,
                portfolio_id=self._target,
                ticker=ticker,
                currency=currency,
                kind=kind,
                target=step,
            )
            for step in steps
        )
        self._session.flush()


class ContributionPlanRepository(_PortfolioScoped):
    """Aporte mensal planejado da carteira, uma linha por mudança de plano."""

    def list_rows(self, user_id: uuid.UUID) -> Sequence[ContributionPlanRow]:
        return self._session.scalars(
            select(ContributionPlanRow)
            .where(self._owned(ContributionPlanRow, user_id))
            .order_by(
                ContributionPlanRow.portfolio_id,
                ContributionPlanRow.currency,
                ContributionPlanRow.start_month,
            )
        ).all()

    def set(self, user_id: uuid.UUID, currency: str, start: date, amount: Decimal) -> None:
        """Vale de `start` em diante; mudar de novo no mesmo mês troca o valor."""
        self._session.execute(
            insert(ContributionPlanRow)
            .values(
                user_id=user_id,
                portfolio_id=self._target,
                currency=currency,
                start_month=start,
                monthly_amount=amount,
            )
            .on_conflict_do_update(
                index_elements=["portfolio_id", "currency", "start_month"],
                set_={"monthly_amount": amount, "updated_at": func.now()},
                where=ContributionPlanRow.user_id == user_id,
            )
        )


class DollarConversionRepository(_PortfolioScoped):
    """Conversões de reais em dólares da carteira, e a volta."""

    def list_rows(self, user_id: uuid.UUID) -> Sequence[DollarConversionRow]:
        return self._session.scalars(
            select(DollarConversionRow)
            .where(self._owned(DollarConversionRow, user_id))
            .order_by(DollarConversionRow.converted_on, DollarConversionRow.id)
        ).all()

    def get(self, user_id: uuid.UUID, conversion_id: uuid.UUID) -> DollarConversionRow | None:
        return self._session.scalars(
            select(DollarConversionRow).where(
                self._owned(DollarConversionRow, user_id), DollarConversionRow.id == conversion_id
            )
        ).one_or_none()

    def add(self, user_id: uuid.UUID, row: DollarConversionRow) -> uuid.UUID:
        row.user_id, row.portfolio_id = user_id, self._target
        self._session.add(row)
        self._session.flush()
        return row.id

    def delete(self, row: DollarConversionRow) -> None:
        self._session.delete(row)

    def linked_entries(self, user_id: uuid.UUID) -> set[uuid.UUID]:
        """Lançamentos já ligados, em qualquer carteira da pessoa."""
        return {
            key
            for key in self._session.scalars(
                select(DollarConversionRow.entry_id).where(DollarConversionRow.user_id == user_id)
            )
            if key is not None
        }


class AllocationRepository(_PortfolioScoped):
    """Metas (%) por classe, separadas por moeda."""

    def list_rows(self, user_id: uuid.UUID) -> Sequence[AllocationTargetRow]:
        """As linhas com a carteira de cada uma (exportação da pessoa inteira)."""
        return self._session.scalars(
            select(AllocationTargetRow)
            .where(self._owned(AllocationTargetRow, user_id))
            .order_by(
                AllocationTargetRow.portfolio_id,
                AllocationTargetRow.currency,
                AllocationTargetRow.asset_class,
            )
        ).all()

    def targets(self, user_id: uuid.UUID) -> dict[str, dict[str, Decimal]]:
        rows = self._session.execute(
            select(
                AllocationTargetRow.currency,
                AllocationTargetRow.asset_class,
                AllocationTargetRow.target_pct,
            ).where(self._owned(AllocationTargetRow, user_id))
        )
        result: dict[str, dict[str, Decimal]] = {}
        for currency, asset_class, target in rows:
            result.setdefault(currency, {})[asset_class] = target
        return result

    def custom_target_rows(self, user_id: uuid.UUID) -> Sequence[CustomClassTargetRow]:
        """Metas das classes criadas pela pessoa."""
        return self._session.scalars(
            select(CustomClassTargetRow)
            .where(self._owned(CustomClassTargetRow, user_id))
            .order_by(CustomClassTargetRow.portfolio_id, CustomClassTargetRow.custom_class_id)
        ).all()

    def replace_targets(
        self,
        user_id: uuid.UUID,
        currency: str,
        targets: Mapping[str, Decimal],
        custom: Mapping[uuid.UUID, Decimal] | None = None,
    ) -> None:
        """Troca todas as metas de uma moeda, das classes fixas e das criadas pela pessoa
        (dentro da transação da requisição)."""
        self._session.execute(
            delete(CustomClassTargetRow).where(
                self._owned(CustomClassTargetRow, user_id),
                CustomClassTargetRow.custom_class_id.in_(
                    select(CustomClassRow.id).where(
                        CustomClassRow.user_id == user_id, CustomClassRow.currency == currency
                    )
                ),
            )
        )
        self._session.add_all(
            CustomClassTargetRow(
                user_id=user_id,
                portfolio_id=self._target,
                custom_class_id=class_id,
                target_pct=target,
            )
            for class_id, target in (custom or {}).items()
        )
        self._session.flush()
        self._session.execute(
            delete(AllocationTargetRow).where(
                self._owned(AllocationTargetRow, user_id),
                AllocationTargetRow.currency == currency,
            )
        )
        if targets:
            self._session.execute(
                insert(AllocationTargetRow).values(
                    [
                        {
                            "user_id": user_id,
                            "portfolio_id": self._target,
                            "currency": currency,
                            "asset_class": asset_class,
                            "target_pct": target,
                        }
                        for asset_class, target in targets.items()
                    ]
                )
            )


class ReserveRepository:
    """Metas da pessoa: a da reserva de emergência (por moeda) e as de patrimônio e renda
    passiva (`financial_goals`)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def financial_goals(self, user_id: uuid.UUID) -> Sequence[FinancialGoalRow]:
        return self._session.scalars(
            select(FinancialGoalRow)
            .where(FinancialGoalRow.user_id == user_id)
            .order_by(FinancialGoalRow.kind)
        ).all()

    def set_financial_goal(
        self, user_id: uuid.UUID, kind: str, target: Decimal, target_month: date | None
    ) -> None:
        values = {"target": target, "target_month": target_month}
        statement = insert(FinancialGoalRow).values(user_id=user_id, kind=kind, **values)
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id", "kind"], set_={**values, "updated_at": func.now()}
            )
        )

    def delete_financial_goal(self, user_id: uuid.UUID, kind: str) -> bool:
        found = self._session.scalar(
            delete(FinancialGoalRow)
            .where(FinancialGoalRow.user_id == user_id, FinancialGoalRow.kind == kind)
            .returning(FinancialGoalRow.kind)
        )
        return found is not None

    def scenarios(self, user_id: uuid.UUID) -> Sequence[SimulatorScenarioRow]:
        return self._session.scalars(
            select(SimulatorScenarioRow)
            .where(SimulatorScenarioRow.user_id == user_id)
            .order_by(SimulatorScenarioRow.created_at, SimulatorScenarioRow.id)
        ).all()

    def scenario(self, user_id: uuid.UUID, scenario_id: uuid.UUID) -> SimulatorScenarioRow | None:
        return self._session.scalar(
            select(SimulatorScenarioRow).where(
                SimulatorScenarioRow.user_id == user_id, SimulatorScenarioRow.id == scenario_id
            )
        )

    def add_scenario(self, row: SimulatorScenarioRow) -> uuid.UUID:
        self._session.add(row)
        self._session.flush()
        return row.id

    def delete_scenario(self, row: SimulatorScenarioRow) -> None:
        self._session.delete(row)

    def objectives(self, user_id: uuid.UUID) -> Sequence[ObjectiveRow]:
        return self._session.scalars(
            select(ObjectiveRow)
            .where(ObjectiveRow.user_id == user_id)
            .order_by(ObjectiveRow.created_at, ObjectiveRow.id)
        ).all()

    def objective(self, user_id: uuid.UUID, objective_id: uuid.UUID) -> ObjectiveRow | None:
        return self._session.scalar(
            select(ObjectiveRow).where(
                ObjectiveRow.user_id == user_id, ObjectiveRow.id == objective_id
            )
        )

    def count_objectives(self, user_id: uuid.UUID) -> int:
        return (
            self._session.scalar(
                select(func.count())
                .select_from(ObjectiveRow)
                .where(ObjectiveRow.user_id == user_id)
            )
            or 0
        )

    def finance_account(
        self, user_id: uuid.UUID, account_id: uuid.UUID
    ) -> FinanceAccountRow | None:
        return self._session.scalar(
            select(FinanceAccountRow).where(
                FinanceAccountRow.user_id == user_id, FinanceAccountRow.id == account_id
            )
        )

    def box(self, user_id: uuid.UUID, holding_id: uuid.UUID) -> HoldingRow | None:
        """A caixinha da pessoa, em qualquer carteira dela."""
        return self._session.scalar(
            select(HoldingRow).where(
                HoldingRow.user_id == user_id, HoldingRow.id == holding_id, HoldingRow.is_box
            )
        )

    def is_expense_category(self, user_id: uuid.UUID, category_id: uuid.UUID) -> bool:
        return (
            self._session.scalar(
                select(FinanceCategoryRow.id).where(
                    FinanceCategoryRow.user_id == user_id,
                    FinanceCategoryRow.id == category_id,
                    FinanceCategoryRow.kind == "expense",
                )
            )
            is not None
        )

    def add_objective(self, row: ObjectiveRow) -> uuid.UUID:
        self._session.add(row)
        self._session.flush()
        return row.id

    def delete_objective(self, user_id: uuid.UUID, objective_id: uuid.UUID) -> bool:
        found = self._session.scalar(
            delete(ObjectiveRow)
            .where(ObjectiveRow.user_id == user_id, ObjectiveRow.id == objective_id)
            .returning(ObjectiveRow.id)
        )
        return found is not None

    def goals(self, user_id: uuid.UUID) -> Sequence[ReserveGoalRow]:
        return self._session.scalars(
            select(ReserveGoalRow)
            .where(ReserveGoalRow.user_id == user_id)
            .order_by(ReserveGoalRow.currency)
        ).all()

    def set_goal(
        self, user_id: uuid.UUID, currency: str, monthly_cost: Decimal, months: int
    ) -> None:
        statement = (
            insert(ReserveGoalRow)
            .values(user_id=user_id, currency=currency, monthly_cost=monthly_cost, months=months)
            .on_conflict_do_update(
                index_elements=["user_id", "currency"],
                set_={"monthly_cost": monthly_cost, "months": months, "updated_at": func.now()},
            )
        )
        self._session.execute(statement)

    def delete_goal(self, user_id: uuid.UUID, currency: str) -> bool:
        result = self._session.execute(
            delete(ReserveGoalRow)
            .where(ReserveGoalRow.user_id == user_id, ReserveGoalRow.currency == currency)
            .returning(ReserveGoalRow.currency)
        )
        return bool(result.all())


class ConcentrationRepository:
    """Limites de concentração da pessoa (sempre do usuário da sessão)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: uuid.UUID) -> tuple[Decimal | None, Decimal | None]:
        row = self._session.execute(
            select(ConcentrationLimitRow.asset_pct, ConcentrationLimitRow.class_pct).where(
                ConcentrationLimitRow.user_id == user_id
            )
        ).first()
        return (row[0], row[1]) if row is not None else (None, None)

    def set(self, user_id: uuid.UUID, asset_pct: Decimal | None, class_pct: Decimal | None) -> None:
        self._session.execute(
            insert(ConcentrationLimitRow)
            .values(user_id=user_id, asset_pct=asset_pct, class_pct=class_pct)
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={"asset_pct": asset_pct, "class_pct": class_pct, "updated_at": func.now()},
            )
        )


@dataclass(frozen=True, slots=True)
class RebalanceReminder:
    distance_points: Decimal | None = None
    every_months: int | None = None
    reviewed_on: date | None = None


class RebalanceRepository:
    """Lembrete de rebalancear da pessoa (sempre do usuário da sessão)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: uuid.UUID) -> RebalanceReminder:
        row = self._session.execute(
            select(
                RebalanceReminderRow.distance_points,
                RebalanceReminderRow.every_months,
                RebalanceReminderRow.reviewed_on,
            ).where(RebalanceReminderRow.user_id == user_id)
        ).first()
        return RebalanceReminder(*row) if row is not None else RebalanceReminder()

    def set(
        self,
        user_id: uuid.UUID,
        distance_points: Decimal | None,
        every_months: int | None,
        today: date,
    ) -> None:
        """Troca as preferências. Ligar o intervalo começa a contar hoje; mudar um intervalo
        já ligado mantém a última revisão."""
        values = {"distance_points": distance_points, "every_months": every_months}
        start = today if every_months is not None else None
        self._session.execute(
            insert(RebalanceReminderRow)
            .values(user_id=user_id, reviewed_on=start, **values)
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    **values,
                    "reviewed_on": case(
                        (RebalanceReminderRow.every_months.is_(None), start),
                        else_=RebalanceReminderRow.reviewed_on,
                    ),
                    "updated_at": func.now(),
                },
            )
        )

    def mark_reviewed(self, user_id: uuid.UUID, today: date) -> None:
        self._session.execute(
            insert(RebalanceReminderRow)
            .values(user_id=user_id, reviewed_on=today)
            .on_conflict_do_update(
                index_elements=["user_id"], set_={"reviewed_on": today, "updated_at": func.now()}
            )
        )
