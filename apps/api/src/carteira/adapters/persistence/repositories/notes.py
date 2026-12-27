"""Notas de corretagem e aluguel."""

import uuid
from collections.abc import Mapping, Sequence

from sqlalchemy import (
    delete,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import insert

from carteira.adapters.persistence.models import (
    AssetProfileRow,
    BrokerageNoteFeeRow,
    BrokerageNoteRow,
    LendingSettlementRow,
    NoteTitleRow,
)
from carteira.adapters.persistence.repositories.base import _PortfolioScoped

# Fonte dos lançamentos que uma nota de corretagem criou (ADR 0028).
NOTE_SOURCE = "brokerage_note"


class LendingRepository(_PortfolioScoped):
    """Liquidações de aluguel lidas das notas, por carteira."""

    def known_keys(self, user_id: uuid.UUID, keys: Sequence[str]) -> set[str]:
        """Quais destas `dedupe_key` a carteira já tem."""
        return set(
            self._session.scalars(
                select(LendingSettlementRow.dedupe_key).where(
                    self._owned(LendingSettlementRow, user_id),
                    LendingSettlementRow.dedupe_key.in_(keys),
                )
            )
        )

    def add(self, rows: Sequence[LendingSettlementRow]) -> None:
        """Grava na carteira em uso; o chamador já tirou as repetidas."""
        for row in rows:
            row.portfolio_id = self._target
            self._session.add(row)
        self._session.flush()

    def list_rows(self, user_id: uuid.UUID) -> Sequence[LendingSettlementRow]:
        return self._session.scalars(
            select(LendingSettlementRow)
            .where(self._owned(LendingSettlementRow, user_id))
            .order_by(
                LendingSettlementRow.settled_on.desc(),
                LendingSettlementRow.ticker,
                LendingSettlementRow.id,
            )
        ).all()

    def delete(self, user_id: uuid.UUID, row_id: uuid.UUID) -> bool:
        found = self._session.scalar(
            delete(LendingSettlementRow)
            .where(self._owned(LendingSettlementRow, user_id), LendingSettlementRow.id == row_id)
            .returning(LendingSettlementRow.id)
        )
        return found is not None

    def delete_note(self, user_id: uuid.UUID, note_number: str) -> int:
        """Apaga todos os contratos da nota (na carteira em uso); devolve quantos."""
        found = self._session.scalars(
            delete(LendingSettlementRow)
            .where(
                self._owned(LendingSettlementRow, user_id),
                LendingSettlementRow.note_number == note_number,
            )
            .returning(LendingSettlementRow.id)
        ).all()
        return len(found)

    def count(self, user_id: uuid.UUID) -> int:
        """Para o teto: a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(LendingSettlementRow)
                .where(LendingSettlementRow.user_id == user_id)
            )
            or 0
        )


class BrokerageNoteRepository(_PortfolioScoped):
    """Notas de corretagem aplicadas e o que cada uma mudou nos lançamentos (ADR 0017)."""

    def find_by_key(self, user_id: uuid.UUID, dedupe_key: str) -> BrokerageNoteRow | None:
        return self._session.scalar(
            select(BrokerageNoteRow).where(
                self._owned(BrokerageNoteRow, user_id), BrokerageNoteRow.dedupe_key == dedupe_key
            )
        )

    def get(self, user_id: uuid.UUID, note_id: uuid.UUID) -> BrokerageNoteRow | None:
        return self._session.scalar(
            select(BrokerageNoteRow).where(
                self._owned(BrokerageNoteRow, user_id), BrokerageNoteRow.id == note_id
            )
        )

    def list_notes(self, user_id: uuid.UUID) -> list[tuple[BrokerageNoteRow, int]]:
        """Notas da mais recente para a mais antiga, com quantos lançamentos cada uma tem."""
        rows = self._session.execute(
            select(BrokerageNoteRow, func.count(BrokerageNoteFeeRow.id))
            .outerjoin(BrokerageNoteFeeRow, BrokerageNoteFeeRow.note_id == BrokerageNoteRow.id)
            .where(self._owned(BrokerageNoteRow, user_id))
            .group_by(BrokerageNoteRow.id)
            .order_by(BrokerageNoteRow.trade_date.desc(), BrokerageNoteRow.number)
        ).all()
        return [(row, count) for row, count in rows]

    def count(self, user_id: uuid.UUID) -> int:
        """Para o teto: a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(BrokerageNoteRow)
                .where(BrokerageNoteRow.user_id == user_id)
            )
            or 0
        )

    def add(self, row: BrokerageNoteRow) -> BrokerageNoteRow:
        row.portfolio_id = self._target
        self._session.add(row)
        self._session.flush()
        return row

    def add_fee(self, row: BrokerageNoteFeeRow) -> None:
        row.portfolio_id = self._target
        self._session.add(row)

    def fees(self, user_id: uuid.UUID) -> Sequence[BrokerageNoteFeeRow]:
        """Todas as mudanças gravadas por notas nesta carteira (ou na pessoa inteira)."""
        return self._session.scalars(
            select(BrokerageNoteFeeRow)
            .where(self._owned(BrokerageNoteFeeRow, user_id))
            .order_by(BrokerageNoteFeeRow.created_at, BrokerageNoteFeeRow.id)
        ).all()

    def fees_of(self, user_id: uuid.UUID, note_id: uuid.UUID) -> Sequence[BrokerageNoteFeeRow]:
        return self._session.scalars(
            select(BrokerageNoteFeeRow).where(
                self._owned(BrokerageNoteFeeRow, user_id), BrokerageNoteFeeRow.note_id == note_id
            )
        ).all()

    def title_tickers(self, user_id: uuid.UUID) -> dict[str, str]:
        """Título da nota → código, da pessoa inteira (vale em todas as carteiras)."""
        query = select(NoteTitleRow.title, NoteTitleRow.ticker).where(
            NoteTitleRow.user_id == user_id
        )
        return {title: ticker for title, ticker in self._session.execute(query)}  # noqa: C416

    def company_names(self, user_id: uuid.UUID) -> dict[str, str]:
        """Código → razão social do cadastro da pessoa (para sugerir o código de um título)."""
        query = (
            select(AssetProfileRow.ticker, AssetProfileRow.legal_name)
            .where(AssetProfileRow.user_id == user_id, AssetProfileRow.legal_name.is_not(None))
            .order_by(AssetProfileRow.ticker)
        )
        return {ticker: name for ticker, name in self._session.execute(query) if name}

    def remember_titles(self, user_id: uuid.UUID, tickers: Mapping[str, str]) -> None:
        for title, ticker in sorted(tickers.items()):
            self._session.execute(
                insert(NoteTitleRow)
                .values(user_id=user_id, title=title, ticker=ticker)
                .on_conflict_do_update(
                    index_elements=["user_id", "title"],
                    set_={"ticker": ticker, "updated_at": func.now()},
                )
            )

    def created_trades(self, user_id: uuid.UUID) -> set[uuid.UUID]:
        """Lançamentos que uma nota criou (nesta carteira)."""
        return set(
            self._session.scalars(
                select(BrokerageNoteFeeRow.trade_id).where(
                    self._owned(BrokerageNoteFeeRow, user_id), BrokerageNoteFeeRow.is_created
                )
            )
        )

    def delete(self, user_id: uuid.UUID, note_id: uuid.UUID) -> None:
        """A nota e, em cascata, o registro do que ela mudou (os lançamentos ficam)."""
        self._session.execute(
            delete(BrokerageNoteRow).where(
                self._owned(BrokerageNoteRow, user_id), BrokerageNoteRow.id == note_id
            )
        )
