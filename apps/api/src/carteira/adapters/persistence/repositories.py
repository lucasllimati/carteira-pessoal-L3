"""Repositórios: toda consulta a dado de usuário filtra por `user_id` aqui (regra sql.md)."""

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import ImportRow, SessionRow, TradeRow, UserRow
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_email(self, email: str) -> UserRow | None:
        return self._session.scalar(select(UserRow).where(UserRow.email == email))

    def get(self, user_id: uuid.UUID) -> UserRow | None:
        return self._session.get(UserRow, user_id)

    def add(self, email: str, password_hash: str) -> UserRow | None:
        """Cria a conta; None se o e-mail já existir (corrida com outro cadastro)."""
        row = UserRow(email=email, password_hash=password_hash)
        try:
            with self._session.begin_nested():
                self._session.add(row)
        except IntegrityError:
            return None
        return row

    def count(self) -> int:
        return self._session.scalar(select(func.count()).select_from(UserRow)) or 0

    def delete(self, user_id: uuid.UUID) -> None:
        """Apaga a conta; o `ON DELETE CASCADE` leva sessões, importações e lançamentos."""
        self._session.execute(delete(UserRow).where(UserRow.id == user_id))


class SessionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, user_id: uuid.UUID, token_hash: str, expires_at: datetime) -> None:
        self._session.add(SessionRow(token_hash=token_hash, user_id=user_id, expires_at=expires_at))
        self._session.flush()

    def user_for(self, token_hash: str, now: datetime) -> uuid.UUID | None:
        return self._session.scalar(
            select(SessionRow.user_id).where(
                SessionRow.token_hash == token_hash, SessionRow.expires_at > now
            )
        )

    def remove(self, token_hash: str) -> None:
        self._session.execute(delete(SessionRow).where(SessionRow.token_hash == token_hash))

    def remove_expired(self, now: datetime) -> None:
        self._session.execute(delete(SessionRow).where(SessionRow.expires_at <= now))

    def list_active(self, user_id: uuid.UUID, now: datetime) -> Sequence[SessionRow]:
        return self._session.scalars(
            select(SessionRow)
            .where(SessionRow.user_id == user_id, SessionRow.expires_at > now)
            .order_by(SessionRow.created_at)
        ).all()

    def remove_all_except(self, user_id: uuid.UUID, keep_token_hash: str) -> int:
        """Encerra as outras sessões do usuário. Devolve quantas existiam."""
        removed = self._session.scalars(
            delete(SessionRow)
            .where(SessionRow.user_id == user_id, SessionRow.token_hash != keep_token_hash)
            .returning(SessionRow.token_hash)
        ).all()
        return len(removed)


_LOCK_SPACE = 2**63 - 1  # chave do advisory lock precisa caber em bigint
INSERT_BATCH_SIZE = 1000  # 11 parâmetros por linha; o Postgres aceita até 65.535


class LedgerRepository:
    """Importações e lançamentos de um usuário."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def lock_user(self, user_id: uuid.UUID) -> None:
        """Serializa importações/exclusões do mesmo usuário até o fim da transação.

        Sem isso, duas importações simultâneas validariam o ledger sem ver uma à outra.
        """
        self._session.execute(select(func.pg_advisory_xact_lock(user_id.int % _LOCK_SPACE)))

    def find_import_by_hash(self, user_id: uuid.UUID, file_sha256: str) -> ImportRow | None:
        return self._session.scalar(
            select(ImportRow).where(
                ImportRow.user_id == user_id, ImportRow.file_sha256 == file_sha256
            )
        )

    def get_import(self, user_id: uuid.UUID, import_id: uuid.UUID) -> ImportRow | None:
        return self._session.scalar(
            select(ImportRow).where(ImportRow.user_id == user_id, ImportRow.id == import_id)
        )

    def list_imports(self, user_id: uuid.UUID) -> Sequence[ImportRow]:
        return self._session.scalars(
            select(ImportRow)
            .where(ImportRow.user_id == user_id)
            .order_by(ImportRow.created_at, ImportRow.id)
        ).all()

    def add_import(
        self,
        *,
        user_id: uuid.UUID,
        source: str,
        file_name: str,
        file_sha256: str,
        trades_read: int,
        trades_inserted: int,
    ) -> ImportRow:
        row = ImportRow(
            user_id=user_id,
            source=source,
            file_name=file_name,
            file_sha256=file_sha256,
            trades_read=trades_read,
            trades_inserted=trades_inserted,
        )
        self._session.add(row)
        self._session.flush()
        return row

    def existing_keys(self, user_id: uuid.UUID, keys: Iterable[str]) -> set[str]:
        wanted = list(keys)
        if not wanted:
            return set()
        found = self._session.scalars(
            select(TradeRow.dedupe_key).where(
                TradeRow.user_id == user_id, TradeRow.dedupe_key.in_(wanted)
            )
        )
        return set(found)

    def add_trades(
        self, user_id: uuid.UUID, import_id: uuid.UUID, trades: Sequence[tuple[Trade, str]]
    ) -> int:
        """Insere ignorando chaves já existentes (idempotente). Devolve quantas entraram."""
        if not trades:
            return 0
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "import_id": import_id,
                "trade_date": trade.trade_date,
                "ticker": trade.ticker,
                "side": trade.side.value,
                "quantity": trade.quantity,
                "unit_price": trade.unit_price.amount,
                "fees": trade.fees.amount,
                "currency": trade.unit_price.currency.value,
                "dedupe_key": key,
            }
            for trade, key in trades
        ]
        inserted = 0
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = (
                insert(TradeRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["user_id", "dedupe_key"])
                .returning(TradeRow.id)
            )
            inserted += len(self._session.scalars(statement).all())
        return inserted

    def list_trades(self, user_id: uuid.UUID) -> list[Trade]:
        return [_to_trade(row) for row in self.list_trade_rows(user_id)]

    def list_trade_rows(self, user_id: uuid.UUID) -> Sequence[TradeRow]:
        """Lançamentos como estão gravados (com id e importação), para a exportação."""
        return self._session.scalars(
            select(TradeRow)
            .where(TradeRow.user_id == user_id)
            .order_by(TradeRow.trade_date, TradeRow.created_at, TradeRow.id)
        ).all()

    def delete_import(self, user_id: uuid.UUID, import_id: uuid.UUID) -> None:
        self._session.execute(
            delete(TradeRow).where(TradeRow.user_id == user_id, TradeRow.import_id == import_id)
        )
        self._session.execute(
            delete(ImportRow).where(ImportRow.user_id == user_id, ImportRow.id == import_id)
        )


def _to_trade(row: TradeRow) -> Trade:
    currency = Currency(row.currency)
    return Trade(
        trade_date=row.trade_date,
        ticker=row.ticker,
        side=TradeSide(row.side),
        quantity=row.quantity,
        unit_price=Money(row.unit_price, currency),
        fees=Money(row.fees, currency),
    )
