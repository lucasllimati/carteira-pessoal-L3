"""Acesso ao banco para a troca da chave mestra (`admin rotate-master-key`).

Lista as chaves de dados (DEKs) embrulhadas de todas as pessoas, travando as linhas, e lê e
regrava os campos cifrados de uma pessoa. Não cifra nem decifra nada: quem faz isso é
`application/key_rotation.py`. É a única parte do código que lê dados de **todas** as
pessoas, e só roda pelo comando do administrador, nunca por uma rota.

`SEALED_COLUMNS` lista toda coluna cifrada com a chave da pessoa. Coluna cifrada nova
precisa entrar aqui (o teste `test_every_binary_column_is_rotated` cobra): senão a troca
deixaria o valor preso à chave de dados antiga. A lixeira guarda linhas inteiras em JSON, com
esses mesmos campos cifrados dentro: `trash` e `save_trash`.
"""

import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Column, Table, bindparam, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import (
    DeletedItemRow,
    FinanceAccountRow,
    FinanceAttachmentRow,
    FinanceBankAccessRow,
    FinanceBankLinkRow,
    FinanceForecastRow,
    FinanceIncomeCreditRow,
    FinanceLoanRow,
    FinancePayableRow,
    FinanceReceivableRow,
    FinanceRecurringRow,
    FinanceReimbursementRow,
    FinanceRewardRow,
    FinanceRuleRow,
    FinanceSplitRuleRow,
    FinanceTransactionRow,
    FinanceWarrantyRow,
    KeyCheckRow,
    PhoneNoticeRow,
    UserRow,
    UserTotpRow,
)

_BATCH = 1000
_VALUE_BATCH = 50  # valores lidos por vez na troca (comprovantes: até ~100 MB)


@dataclass(frozen=True, slots=True)
class SealedColumn:
    """Uma coluna cifrada; `name` (tabela.coluna) é o contexto (AAD) usado ao cifrar."""

    table: Table
    column: str

    @property
    def name(self) -> str:
        return f"{self.table.name}.{self.column}"

    @property
    def key(self) -> Column[object]:
        """A chave da linha dentro da pessoa: a primária, sem o `user_id` se ela for composta."""
        columns = list(self.table.primary_key.columns)
        if len(columns) > 1:
            columns = [column for column in columns if column.name != "user_id"]
        (primary,) = columns
        return primary


def _sealed(row: type, column: str) -> SealedColumn:
    table = row.__table__  # type: ignore[attr-defined]  # modelos declarativos
    return SealedColumn(table, column)


SEALED_COLUMNS: tuple[SealedColumn, ...] = (
    _sealed(UserTotpRow, "secret"),
    _sealed(FinanceAccountRow, "number_last4"),
    _sealed(FinanceBankAccessRow, "client_id"),
    _sealed(FinanceBankAccessRow, "client_secret"),
    _sealed(FinanceBankLinkRow, "item_id"),
    _sealed(FinanceBankLinkRow, "external_id"),
    _sealed(FinanceTransactionRow, "description"),
    _sealed(FinanceTransactionRow, "note"),
    _sealed(FinanceTransactionRow, "title"),
    _sealed(FinanceTransactionRow, "reminder"),
    _sealed(FinanceTransactionRow, "related"),
    _sealed(FinanceForecastRow, "name"),
    _sealed(FinanceLoanRow, "name"),
    _sealed(FinanceRewardRow, "name"),
    _sealed(FinanceRecurringRow, "description"),
    _sealed(FinanceRuleRow, "pattern"),
    _sealed(FinanceRuleRow, "title"),
    _sealed(FinanceAttachmentRow, "content"),
    _sealed(FinanceWarrantyRow, "name"),
    _sealed(FinanceWarrantyRow, "content"),
    _sealed(FinanceIncomeCreditRow, "who"),
    _sealed(FinancePayableRow, "who"),
    _sealed(FinancePayableRow, "note"),
    _sealed(FinanceReceivableRow, "who"),
    _sealed(FinanceReceivableRow, "note"),
    _sealed(FinanceReceivableRow, "details"),
    _sealed(FinanceReimbursementRow, "who"),
    _sealed(FinanceSplitRuleRow, "who"),
    _sealed(FinanceSplitRuleRow, "pattern"),
    _sealed(PhoneNoticeRow, "detail"),
)


class KeyRotationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def lock_data_keys(self) -> Sequence[tuple[uuid.UUID, bytes]]:
        """As DEKs embrulhadas de todas as pessoas que têm uma. Trava **todas** as linhas de
        `users` (`FOR UPDATE`): uma DEK criada no meio da troca espera o commit."""
        # Regravar o texto cifrado não é uma mudança: o histórico do lançamento não anota.
        self._session.execute(text("SELECT set_config('carteira.quiet', 'on', true)"))
        rows = self._session.execute(
            select(UserRow.id, UserRow.data_key).order_by(UserRow.id).with_for_update()
        ).all()
        return [(row.id, row.data_key) for row in rows if row.data_key is not None]

    def set_data_key(self, user_id: uuid.UUID, wrapped: bytes) -> None:
        self._session.execute(update(UserRow).where(UserRow.id == user_id).values(data_key=wrapped))

    def sealed_batches(
        self, column: SealedColumn, user_id: uuid.UUID
    ) -> Iterator[list[tuple[object, bytes]]]:
        """(chave primária, valor cifrado) da pessoa nesta coluna, sem os nulos, em lotes de
        `_VALUE_BATCH`: um comprovante tem até 2 MB, e a memória fica limitada ao lote."""
        value = column.table.c[column.column]
        # FOR UPDATE: um pedido que mude o valor no meio espera a troca (sem "lost update").
        keys = self._session.scalars(
            select(column.key)
            .where(column.table.c.user_id == user_id, value.is_not(None))
            .order_by(column.key)
            .with_for_update()
        ).all()
        for start in range(0, len(keys), _VALUE_BATCH):
            chunk = keys[start : start + _VALUE_BATCH]
            rows = self._session.execute(
                select(column.key, value).where(
                    column.table.c.user_id == user_id, column.key.in_(chunk)
                )
            ).all()
            yield [(row[0], row[1]) for row in rows]

    def reseal(
        self, column: SealedColumn, user_id: uuid.UUID, values: Sequence[tuple[object, bytes]]
    ) -> None:
        """Regrava os valores (já cifrados de novo) da pessoa em lotes, pela chave primária."""
        statement = (
            update(column.table)
            .where(column.key == bindparam("row_key"), column.table.c.user_id == user_id)
            .values({column.column: bindparam("sealed_value")})
        )
        for start in range(0, len(values), _BATCH):
            chunk = values[start : start + _BATCH]
            self._session.execute(
                statement, [{"row_key": key, "sealed_value": sealed} for key, sealed in chunk]
            )

    def trash(self, user_id: uuid.UUID) -> Sequence[DeletedItemRow]:
        """A lixeira da pessoa, travada até o fim da troca."""
        return self._session.scalars(
            select(DeletedItemRow).where(DeletedItemRow.user_id == user_id).with_for_update()
        ).all()

    def save_trash(self, item: DeletedItemRow, rows: list[dict[str, Any]]) -> None:
        item.rows = rows
        self._session.flush()

    def other_connections(self) -> int:
        """Outras conexões abertas neste banco (a API no ar mantém algumas no pool)."""
        found = self._session.scalar(
            select(func.count())
            .select_from(text("pg_stat_activity"))
            .where(
                text("datname = current_database()"),
                text("pid <> pg_backend_pid()"),
            )
        )
        return int(found or 0)

    def fingerprint(self, purpose: str) -> str | None:
        """A impressão gravada; `None` se não há (ou se a tabela ainda não existe: o
        backup antes de migrar roda com o banco na migração anterior)."""
        if self._session.scalar(text("SELECT to_regclass('key_checks')")) is None:
            return None
        return self._session.scalar(
            select(KeyCheckRow.fingerprint).where(KeyCheckRow.purpose == purpose)
        )

    def save_fingerprint(self, purpose: str, fingerprint: str) -> None:
        statement = insert(KeyCheckRow).values(purpose=purpose, fingerprint=fingerprint)
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[KeyCheckRow.purpose],
                set_={"fingerprint": fingerprint, "updated_at": func.now()},
            )
        )
