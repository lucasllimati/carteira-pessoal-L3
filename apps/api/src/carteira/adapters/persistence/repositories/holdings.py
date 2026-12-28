"""Renda fixa e outros investimentos."""

import uuid
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    delete,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import insert

from carteira.adapters.persistence.models import (
    HoldingEntryRow,
    HoldingRow,
)
from carteira.adapters.persistence.repositories.base import INSERT_BATCH_SIZE, _PortfolioScoped
from carteira.domain.holdings import HoldingEntry


class HoldingRepository(_PortfolioScoped):
    """Investimentos acompanhados pelo valor e os movimentos de cada um."""

    def list_rows(self, user_id: uuid.UUID) -> Sequence[HoldingRow]:
        return self._session.scalars(
            select(HoldingRow)
            .where(self._owned(HoldingRow, user_id))
            .order_by(HoldingRow.name, HoldingRow.id)
        ).all()

    def get(self, user_id: uuid.UUID, holding_id: uuid.UUID) -> HoldingRow | None:
        return self._session.scalar(
            select(HoldingRow).where(self._owned(HoldingRow, user_id), HoldingRow.id == holding_id)
        )

    def count(self, user_id: uuid.UUID) -> int:
        """Para o teto (`application/limits.py`): conta a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count()).select_from(HoldingRow).where(HoldingRow.user_id == user_id)
            )
            or 0
        )

    def add(
        self,
        user_id: uuid.UUID,
        *,
        name: str,
        asset_class: str,
        currency: str,
        institution: str | None,
        is_emergency_reserve: bool,
        source_ref: str | None = None,
        maturity_date: date | None = None,
        rate_label: str | None = None,
        index_kind: str | None = None,
        index_rate: Decimal | None = None,
        treasury_bond: str | None = None,
        treasury_quantity: Decimal | None = None,
        tax_regime: str | None = None,
        fund: tuple[str, Decimal] | None = None,
        pension_plan: str | None = None,
        pension_regime: str | None = None,
        custom_class_id: uuid.UUID | None = None,
        is_box: bool = False,
        description: str | None = None,
    ) -> HoldingRow:
        row = HoldingRow(
            user_id=user_id,
            portfolio_id=self._target,
            name=name,
            asset_class=asset_class,
            currency=currency,
            institution=institution,
            is_emergency_reserve=is_emergency_reserve,
            source_ref=source_ref,
            maturity_date=maturity_date,
            rate_label=rate_label,
            index_kind=index_kind,
            index_rate=index_rate,
            treasury_bond=treasury_bond,
            treasury_quantity=treasury_quantity,
            tax_regime=tax_regime,
            fund_cnpj=None if fund is None else fund[0],
            fund_quotas=None if fund is None else fund[1],
            pension_plan=pension_plan,
            pension_regime=pension_regime,
            custom_class_id=custom_class_id,
            is_box=is_box,
            description=description,
        )
        self._session.add(row)
        self._session.flush()
        return row

    def by_source_refs(self, user_id: uuid.UUID, refs: Iterable[str]) -> dict[str, HoldingRow]:
        wanted = list(refs)
        if not wanted:
            return {}
        rows = self._session.scalars(
            select(HoldingRow).where(
                self._owned(HoldingRow, user_id), HoldingRow.source_ref.in_(wanted)
            )
        ).all()
        return {row.source_ref: row for row in rows if row.source_ref is not None}

    def delete(self, user_id: uuid.UUID, holding_id: uuid.UUID) -> None:
        self._session.execute(
            delete(HoldingRow).where(self._owned(HoldingRow, user_id), HoldingRow.id == holding_id)
        )

    def holdings_of_import(self, user_id: uuid.UUID, import_id: uuid.UUID) -> set[uuid.UUID]:
        """Investimentos que receberam movimentos desta importação."""
        return set(
            self._session.scalars(
                select(HoldingEntryRow.holding_id)
                .where(
                    self._owned(HoldingEntryRow, user_id), HoldingEntryRow.import_id == import_id
                )
                .distinct()
            )
        )

    def delete_empty_imported(self, user_id: uuid.UUID, among: Iterable[uuid.UUID]) -> int:
        """Apaga, entre `among`, os criados por importação que ficaram sem movimentos."""
        ids = list(among)
        if not ids:
            return 0
        has_entries = select(HoldingEntryRow.id).where(HoldingEntryRow.holding_id == HoldingRow.id)
        result = self._session.execute(
            delete(HoldingRow)
            .where(
                self._owned(HoldingRow, user_id),
                HoldingRow.id.in_(ids),
                HoldingRow.source_ref.is_not(None),
                ~has_entries.exists(),
            )
            .returning(HoldingRow.id)
        )
        return len(result.all())

    def entry_rows(
        self, user_id: uuid.UUID, holding_id: uuid.UUID | None = None
    ) -> Sequence[HoldingEntryRow]:
        """Os movimentos do usuário (ou de um investimento), por data."""
        query = select(HoldingEntryRow).where(self._owned(HoldingEntryRow, user_id))
        if holding_id is not None:
            query = query.where(HoldingEntryRow.holding_id == holding_id)
        return self._session.scalars(
            query.order_by(
                HoldingEntryRow.entry_date, HoldingEntryRow.created_at, HoldingEntryRow.id
            )
        ).all()

    def count_entries(self, user_id: uuid.UUID) -> int:
        """Para o teto (`application/limits.py`): conta a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(HoldingEntryRow)
                .where(HoldingEntryRow.user_id == user_id)
            )
            or 0
        )

    def existing_entry_keys(self, user_id: uuid.UUID, keys: Iterable[str]) -> set[str]:
        wanted = list(keys)
        if not wanted:
            return set()
        return set(
            self._session.scalars(
                select(HoldingEntryRow.dedupe_key).where(
                    self._owned(HoldingEntryRow, user_id), HoldingEntryRow.dedupe_key.in_(wanted)
                )
            )
        )

    def add_entries(
        self,
        user_id: uuid.UUID,
        import_id: uuid.UUID | None,
        entries: Sequence[tuple[uuid.UUID, HoldingEntry, str]],
    ) -> list[uuid.UUID]:
        """(investimento, movimento, chave); ignora chaves existentes. Devolve ids novos."""
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "holding_id": holding_id,
                "import_id": import_id,
                "entry_date": entry.entry_date,
                "kind": entry.kind.value,
                "amount": entry.amount.amount,
                "dedupe_key": key,
            }
            for holding_id, entry, key in entries
        ]
        inserted: list[uuid.UUID] = []
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = (
                insert(HoldingEntryRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
                .returning(HoldingEntryRow.id)
            )
            inserted.extend(self._session.scalars(statement).all())
        return inserted

    def get_entry(self, user_id: uuid.UUID, entry_id: uuid.UUID) -> HoldingEntryRow | None:
        return self._session.scalar(
            select(HoldingEntryRow).where(
                self._owned(HoldingEntryRow, user_id), HoldingEntryRow.id == entry_id
            )
        )

    def delete_entry(self, user_id: uuid.UUID, entry_id: uuid.UUID) -> None:
        self._session.execute(
            delete(HoldingEntryRow).where(
                self._owned(HoldingEntryRow, user_id), HoldingEntryRow.id == entry_id
            )
        )
