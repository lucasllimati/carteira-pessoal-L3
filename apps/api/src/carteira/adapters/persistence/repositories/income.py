"""Proventos, estimados e anunciados."""

import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    and_,
    bindparam,
    delete,
    func,
    or_,
    select,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import insert

from carteira.adapters.persistence.models import (
    IncomeAnnouncementRow,
    IncomeAutoDismissalRow,
    IncomeEventRow,
    JcpApprovalRow,
)
from carteira.adapters.persistence.repositories.base import (
    _EDITED_INCOME_COLUMNS,
    INSERT_BATCH_SIZE,
    KEY_QUERY_SIZE,
    _PortfolioScoped,
    kept_gross,
    to_income_event,
)
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_auto import Announcement, RealIncome


class IncomeRepository(_PortfolioScoped):
    """Proventos de um usuário (manuais, importados e automáticos)."""

    def list_rows(
        self,
        user_id: uuid.UUID,
        *,
        ticker: str | None = None,
        tickers: Sequence[str] | None = None,
    ) -> Sequence[IncomeEventRow]:
        query = (
            select(IncomeEventRow)
            .where(self._owned(IncomeEventRow, user_id))
            .order_by(IncomeEventRow.pay_date.desc(), IncomeEventRow.created_at.desc())
        )
        if ticker is not None:
            query = query.where(IncomeEventRow.ticker == ticker)
        if tickers is not None:
            query = query.where(IncomeEventRow.ticker.in_(list(tickers)))
        return self._session.scalars(query).all()

    def list_events(self, user_id: uuid.UUID) -> list[IncomeEvent]:
        return [to_income_event(row) for row in self.list_rows(user_id)]

    def codes(self, user_id: uuid.UUID) -> set[str]:
        """Os códigos com provento na carteira (para achar os recibos ligados a um ativo)."""
        return set(
            self._session.scalars(
                select(IncomeEventRow.ticker).where(self._owned(IncomeEventRow, user_id)).distinct()
            )
        )

    def count(self, user_id: uuid.UUID) -> int:
        """Para o teto (`application/limits.py`): conta a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(IncomeEventRow)
                .where(IncomeEventRow.user_id == user_id)
            )
            or 0
        )

    def existing_keys(self, user_id: uuid.UUID, keys: Iterable[str]) -> set[str]:
        return self._saved_keys(IncomeEventRow, user_id, keys, excluded="income")

    def add_events(
        self,
        user_id: uuid.UUID,
        import_id: uuid.UUID | None,
        events: Sequence[tuple[IncomeEvent, str]],
    ) -> list[uuid.UUID]:
        """Insere ignorando chaves já existentes (idempotente). Devolve os ids novos."""
        if not events:
            return []
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "import_id": import_id,
                "ticker": event.ticker,
                "kind": event.kind.value,
                "pay_date": event.pay_date,
                "ex_date": event.ex_date,
                "quantity": event.quantity,
                "amount": event.amount.amount,
                "currency": event.amount.currency.value,
                "dedupe_key": key,
                "origin": "import" if import_id is not None else "manual",
                "per_share": event.per_share if import_id is None else None,
                "gross_amount": None if event.gross is None else event.gross.amount,
                "reimbursement": event.reimbursement,
            }
            for event, key in events
        ]
        inserted: list[uuid.UUID] = []
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = (
                insert(IncomeEventRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
                .returning(IncomeEventRow.id)
            )
            inserted.extend(self._session.scalars(statement).all())
        return inserted

    def add_auto(
        self, user_id: uuid.UUID, items: Sequence[tuple[IncomeEvent, Decimal | None, str]]
    ) -> int:
        """Proventos estimados (origem `auto`): do anúncio da B3, com o bruto, ou do Yahoo,
        por cota. Idempotente pela chave; devolve quantos entraram."""
        if not items:
            return 0
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "import_id": None,
                "ticker": event.ticker,
                "kind": event.kind.value,
                "pay_date": event.pay_date,
                "ex_date": event.ex_date,
                "quantity": event.quantity,
                "amount": event.amount.amount,
                "currency": event.amount.currency.value,
                "dedupe_key": key,
                "origin": "auto",
                "gross_amount": gross,
                "per_share": event.per_share,
            }
            for event, gross, key in items
        ]
        inserted = 0
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            inserted += len(
                self._session.scalars(
                    insert(IncomeEventRow)
                    .values(rows[start : start + INSERT_BATCH_SIZE])
                    .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
                    .returning(IncomeEventRow.id)
                ).all()
            )
        return inserted

    def list_auto(self, user_id: uuid.UUID) -> Sequence[IncomeEventRow]:
        return self._session.scalars(
            select(IncomeEventRow)
            .where(self._owned(IncomeEventRow, user_id), IncomeEventRow.origin == "auto")
            .order_by(IncomeEventRow.pay_date, IncomeEventRow.dedupe_key)
        ).all()

    def update_auto(
        self, user_id: uuid.UUID, changes: Sequence[tuple[uuid.UUID, IncomeEvent, Decimal]]
    ) -> None:
        """Novo valor de cada estimado (a posição na data com mudou no ledger), num UPDATE
        em lote por id (DE-12); o filtro da pessoa, da carteira e da origem `auto` vale para
        cada linha, então id alheio ou de provento manual não muda nada."""
        if not changes:
            return
        self._session.execute(
            update(IncomeEventRow).where(
                self._owned(IncomeEventRow, user_id), IncomeEventRow.origin == "auto"
            ),
            [
                {
                    "id": row_id,
                    "amount": event.amount.amount,
                    "gross_amount": gross,
                    "quantity": event.quantity,
                }
                for row_id, event, gross in changes
            ],
            # O lote com filtro extra não sincroniza a sessão: os objetos já carregados
            # desses ids expiram e são relidos no próximo acesso.
            execution_options={"synchronize_session": None},
        )
        ids = {row_id for row_id, _, _ in changes}
        for obj in list(self._session.identity_map.values()):
            if isinstance(obj, IncomeEventRow) and obj.id in ids:
                self._session.expire(obj)

    def without_record_date(self, user_id: uuid.UUID) -> list[RealIncome[uuid.UUID]]:
        """Proventos reais (do extrato ou manuais) sem a data com, para buscá-la nos
        anúncios da B3."""
        rows = self._session.execute(
            select(
                IncomeEventRow.id,
                IncomeEventRow.ticker,
                IncomeEventRow.kind,
                IncomeEventRow.pay_date,
            ).where(
                self._owned(IncomeEventRow, user_id),
                IncomeEventRow.origin != "auto",
                IncomeEventRow.ex_date.is_(None),
            )
        )
        return [RealIncome(r.id, r.ticker, IncomeKind(r.kind), r.pay_date) for r in rows]

    def save_record_dates(self, user_id: uuid.UUID, found: Sequence[tuple[uuid.UUID, date]]) -> int:
        """Grava a data com achada, num UPDATE em lote por id. Só em provento real da pessoa
        e da carteira que ainda não tem a data: a que a pessoa informou nunca é trocada (as
        datas vêm de `record_dates`, nunca depois do pagamento)."""
        if not found:
            return 0
        self._session.execute(
            update(IncomeEventRow).where(
                self._owned(IncomeEventRow, user_id),
                IncomeEventRow.origin != "auto",
                IncomeEventRow.ex_date.is_(None),
            ),
            [{"id": row_id, "ex_date": day} for row_id, day in found],
            execution_options={"synchronize_session": None},
        )
        ids = {row_id for row_id, _ in found}
        for obj in list(self._session.identity_map.values()):
            if isinstance(obj, IncomeEventRow) and obj.id in ids:
                self._session.expire(obj)
        return len(ids)

    def delete_ids(self, user_id: uuid.UUID, ids: Sequence[uuid.UUID]) -> int:
        """Apaga estimados pelo id (o anúncio mudou ou a posição sumiu). Quantos."""
        if not ids:
            return 0
        removed = self._session.scalars(
            delete(IncomeEventRow)
            .where(
                self._owned(IncomeEventRow, user_id),
                IncomeEventRow.origin == "auto",
                IncomeEventRow.id.in_(list(ids)),
            )
            .returning(IncomeEventRow.id)
        ).all()
        return len(removed)

    def real_events(self, user_id: uuid.UUID) -> list[IncomeEvent]:
        """Proventos manuais e de arquivo (sem os estimados)."""
        return [to_income_event(row) for row in self.list_rows(user_id) if row.origin != "auto"]

    def real_amounts(self, user_id: uuid.UUID) -> dict[tuple[str, IncomeKind, date], list[Decimal]]:
        """Valores dos proventos reais (manuais e do arquivo) por ativo, tipo e pagamento:
        o anúncio que já tem o real não gera estimado (`domain.income_auto.without_real`)."""
        rows = self._session.execute(
            select(
                IncomeEventRow.ticker,
                IncomeEventRow.kind,
                IncomeEventRow.pay_date,
                IncomeEventRow.amount,
            ).where(self._owned(IncomeEventRow, user_id), IncomeEventRow.origin != "auto")
        )
        found: dict[tuple[str, IncomeKind, date], list[Decimal]] = {}
        for row in rows:
            found.setdefault((row.ticker, IncomeKind(row.kind), row.pay_date), []).append(
                row.amount
            )
        return found

    def replace_announcements(
        self,
        user_id: uuid.UUID,
        keep_codes: Collection[str],
        items: Sequence[tuple[str, Announcement]],
        *,
        limit: int,
    ) -> None:
        """Troca os anúncios guardados pelos desta busca; os dos códigos que a B3 não
        respondeu (`keep_codes`, 4 letras) ficam como estavam."""
        owned = self._owned(IncomeAnnouncementRow, user_id)
        kept = func.substr(IncomeAnnouncementRow.ticker, 1, 4).in_(list(keep_codes))
        self._session.execute(delete(IncomeAnnouncementRow).where(owned, ~kept))
        stayed = self._session.scalar(
            select(func.count()).select_from(IncomeAnnouncementRow).where(owned)
        )
        items = items[: max(0, limit - (stayed or 0))]  # o teto vale com os preservados
        if not items:
            return
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "ticker": item.ticker,
                "kind": item.kind.value,
                "rate": item.rate,
                "com_date": item.com_date,
                "pay_date": item.pay_date,
                "approved_on": item.approved_on,
                "dedupe_key": key,
            }
            for key, item in items
        ]
        self._session.execute(
            insert(IncomeAnnouncementRow)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
        )

    def save_jcp_approvals(
        self,
        user_id: uuid.UUID,
        items: Sequence[tuple[str, date, date]],
        *,
        clear: Sequence[tuple[str, date]] = (),
    ) -> None:
        """Data de aprovação de cada JCP (ativo, pagamento, aprovação), da pessoa e não da
        carteira: a B3 pode corrigir o anúncio, então a busca seguinte atualiza a data, e
        `clear` (ativo, pagamento) apaga a de um JCP que voltou sem aprovação válida."""
        for start in range(0, len(clear), INSERT_BATCH_SIZE):
            self._session.execute(
                delete(JcpApprovalRow).where(
                    JcpApprovalRow.user_id == user_id,
                    tuple_(JcpApprovalRow.ticker, JcpApprovalRow.pay_date).in_(
                        list(clear[start : start + INSERT_BATCH_SIZE])
                    ),
                )
            )
        # Uma linha por (ativo, pagamento) no lote: o ON CONFLICT não aceita a mesma duas vezes.
        unique = {(t, p): a for t, p, a in sorted(set(items), reverse=True) if a <= p}
        rows = [
            {"id": uuid.uuid4(), "user_id": user_id, "ticker": t, "pay_date": p, "approved_on": a}
            for (t, p), a in sorted(unique.items())
        ]
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = insert(JcpApprovalRow).values(rows[start : start + INSERT_BATCH_SIZE])
            self._session.execute(
                statement.on_conflict_do_update(
                    index_elements=["user_id", "ticker", "pay_date"],
                    set_={"approved_on": statement.excluded.approved_on, "updated_at": func.now()},
                )
            )

    def jcp_approvals(self, user_id: uuid.UUID) -> dict[tuple[str, date], date]:
        """(ativo, pagamento) → aprovação, da pessoa inteira (dado público da B3)."""
        rows = self._session.execute(
            select(JcpApprovalRow.ticker, JcpApprovalRow.pay_date, JcpApprovalRow.approved_on)
            .where(JcpApprovalRow.user_id == user_id)
            .order_by(JcpApprovalRow.pay_date, JcpApprovalRow.ticker)
        )
        return {(row.ticker, row.pay_date): row.approved_on for row in rows}

    def list_announcements(self, user_id: uuid.UUID) -> Sequence[IncomeAnnouncementRow]:
        return self._session.scalars(
            select(IncomeAnnouncementRow)
            .where(self._owned(IncomeAnnouncementRow, user_id))
            .order_by(
                IncomeAnnouncementRow.pay_date,
                IncomeAnnouncementRow.ticker,
                IncomeAnnouncementRow.dedupe_key,
            )
        ).all()

    def dismiss(self, user_id: uuid.UUID, key: str) -> None:
        """Lembra o estimado que a pessoa excluiu (a próxima busca não o recria)."""
        self._session.execute(
            insert(IncomeAutoDismissalRow)
            .values(user_id=user_id, portfolio_id=self._target, dedupe_key=key)
            .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
        )

    def list_dismissed(self, user_id: uuid.UUID) -> Sequence[IncomeAutoDismissalRow]:
        """Para a exportação LGPD: carteira e chave de cada estimado excluído."""
        return self._session.scalars(
            select(IncomeAutoDismissalRow)
            .where(self._owned(IncomeAutoDismissalRow, user_id))
            .order_by(IncomeAutoDismissalRow.created_at, IncomeAutoDismissalRow.dedupe_key)
        ).all()

    def dismissed_keys(self, user_id: uuid.UUID) -> set[str]:
        return set(
            self._session.scalars(
                select(IncomeAutoDismissalRow.dedupe_key).where(
                    self._owned(IncomeAutoDismissalRow, user_id)
                )
            )
        )

    def remove_auto(self, user_id: uuid.UUID, keys: Iterable[tuple[str, IncomeKind, date]]) -> int:
        """Apaga os estimados do mesmo ativo, tipo e pagamento (o real chegou). Quantos."""
        wanted = sorted({(ticker, kind.value, day) for ticker, kind, day in keys})
        removed = 0
        for start in range(0, len(wanted), INSERT_BATCH_SIZE):  # 3 parâmetros por trio
            removed += len(
                self._session.scalars(
                    delete(IncomeEventRow)
                    .where(
                        self._owned(IncomeEventRow, user_id),
                        IncomeEventRow.origin == "auto",
                        tuple_(
                            IncomeEventRow.ticker, IncomeEventRow.kind, IncomeEventRow.pay_date
                        ).in_(wanted[start : start + INSERT_BATCH_SIZE]),
                    )
                    .returning(IncomeEventRow.id)
                    # Sem conferir em Python cada provento carregado contra o lote inteiro.
                    .execution_options(synchronize_session="fetch")
                ).all()
            )
        return removed

    def count_history(self, user_id: uuid.UUID) -> int:
        """Estimados do Yahoo da pessoa inteira, todas as carteiras (teto próprio)."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(IncomeEventRow)
                .where(
                    IncomeEventRow.user_id == user_id,
                    IncomeEventRow.origin == "auto",
                    IncomeEventRow.per_share.is_not(None),
                )
            )
            or 0
        )

    def yahoo_rows(self, user_id: uuid.UUID, tickers: Iterable[str]) -> list[IncomeEventRow]:
        """Estimados do histórico do Yahoo (por cota, ADR 0025) destes ativos."""
        codes = sorted(set(tickers))
        if not codes:
            return []
        return list(
            self._session.scalars(
                select(IncomeEventRow).where(
                    self._owned(IncomeEventRow, user_id),
                    IncomeEventRow.origin == "auto",
                    IncomeEventRow.per_share.is_not(None),
                    IncomeEventRow.ticker.in_(codes),
                )
            )
        )

    def per_share_rows(self, user_id: uuid.UUID, tickers: Iterable[str]) -> list[IncomeEventRow]:
        """Proventos por cota destes ativos (ADR 0023), na carteira, para refazer o total.
        Só com carteira: refazer com o ledger da pessoa inteira misturaria carteiras."""
        portfolio_id = self._target
        codes = sorted(set(tickers))
        if not codes:
            return []
        return list(
            self._session.scalars(
                select(IncomeEventRow).where(
                    self._owned(IncomeEventRow, user_id),
                    IncomeEventRow.portfolio_id == portfolio_id,
                    IncomeEventRow.per_share.is_not(None),
                    IncomeEventRow.ticker.in_(codes),
                )
            )
        )

    def check_rows(self, user_id: uuid.UUID) -> list[IncomeEventRow]:
        """Proventos que a central confere: por cota e os do extrato com quantidade."""
        return list(
            self._session.scalars(
                select(IncomeEventRow).where(
                    self._owned(IncomeEventRow, user_id),
                    or_(
                        IncomeEventRow.per_share.is_not(None),
                        and_(
                            IncomeEventRow.import_id.is_not(None),
                            IncomeEventRow.quantity.is_not(None),
                        ),
                    ),
                )
            )
        )

    def rescale_rows(
        self,
        user_id: uuid.UUID,
        changes: Sequence[tuple[uuid.UUID, Decimal, Decimal, str]],
        *,
        gross: Mapping[uuid.UUID, Decimal | None] | None = None,
    ) -> None:
        """Troca quantidade, valor e chave dos proventos por cota refeitos (id, qtd, valor,
        chave), em lote por id. Só linhas por cota da pessoa e da carteira; não marca como
        editado. Duas fases: primeiro solta as chaves velhas do lote (uma linha pode
        herdar a chave de outra), depois grava as novas, sem violar a chave única. `gross`
        (só dos estimados): troca também o bruto, no mesmo UPDATE; sem ele, o bruto fica."""
        if not changes:
            return
        guard = (
            self._owned(IncomeEventRow, user_id),
            IncomeEventRow.portfolio_id == self._target,
            IncomeEventRow.per_share.is_not(None),
        )
        for batch in (
            [{"id": event_id, "dedupe_key": f"rescale:{event_id}"} for event_id, *_ in changes],
            [
                {
                    "id": event_id,
                    "quantity": quantity,
                    "amount": amount,
                    "dedupe_key": key,
                    **({} if gross is None else {"gross_amount": gross.get(event_id)}),
                }
                for event_id, quantity, amount, key in changes
            ],
        ):
            self._session.execute(
                update(IncomeEventRow).where(*guard),
                batch,
                execution_options={"synchronize_session": None},
            )
        ids = {event_id for event_id, *_ in changes}
        for obj in list(self._session.identity_map.values()):
            if isinstance(obj, IncomeEventRow) and obj.id in ids:
                self._session.expire(obj)

    def get(self, user_id: uuid.UUID, event_id: uuid.UUID) -> IncomeEventRow | None:
        return self._session.scalar(
            select(IncomeEventRow).where(
                self._owned(IncomeEventRow, user_id), IncomeEventRow.id == event_id
            )
        )

    def release_keys(self, user_id: uuid.UUID, rows: Sequence[IncomeEventRow]) -> None:
        """Solta as chaves de proventos manuais que vão mudar (chave provisória): as novas
        saem como se as antigas não existissem, sem bater no UNIQUE."""
        if not rows:
            return
        self._session.execute(
            update(IncomeEventRow)
            .where(
                self._owned(IncomeEventRow, user_id),
                IncomeEventRow.id.in_([row.id for row in rows]),
            )
            .values(dedupe_key=func.concat("editing:", IncomeEventRow.id))
            .execution_options(synchronize_session=False)
        )

    def edit_rows(
        self,
        user_id: uuid.UUID,
        edits: Sequence[tuple[IncomeEventRow, IncomeEvent, str | None]],
        *,
        typed: bool = False,
    ) -> None:
        """Corrige proventos no lugar, num lote só: mantém id, origem e importação. A chave
        fica (`None`, o do arquivo) ou vem nova (o manual). `event.ticker` é o código
        original (troca de código: `reapply_aliases` depois)."""
        if not edits:
            return
        now = datetime.now(UTC)
        table = IncomeEventRow.__table__
        statement = (
            update(IncomeEventRow)
            .where(self._owned(IncomeEventRow, user_id), table.c.id == bindparam("row_id"))
            .values(
                {
                    name: bindparam(f"new_{name}", type_=table.c[name].type)
                    for name in _EDITED_INCOME_COLUMNS
                }
            )
            .execution_options(synchronize_session=False)
        )
        values = [
            {
                "row_id": row.id,
                "new_ticker": event.ticker,
                "new_ticker_before": None,
                "new_kind": event.kind.value,
                "new_pay_date": event.pay_date,
                "new_ex_date": event.ex_date,
                "new_quantity": event.quantity,
                "new_amount": event.amount.amount,
                "new_currency": event.amount.currency.value,
                "new_per_share": event.per_share if row.import_id is None else None,
                "new_gross_amount": kept_gross(row, event, typed=typed),
                # Planilha e conferência não trazem a marca: fica a de antes.
                "new_reimbursement": event.reimbursement if typed else row.reimbursement,
                "new_dedupe_key": new_key or row.dedupe_key,
                "new_edited_at": now,
                "new_updated_at": now,
            }
            for row, event, new_key in edits
        ]
        self._session.connection().execute(statement, values)
        for row, _, _ in edits:
            self._session.expire(row)

    def delete_rows(self, user_id: uuid.UUID, rows: Sequence[IncomeEventRow]) -> None:
        """Exclui vários de uma vez; os de arquivo deixam a chave lembrada. Sem sincronizar a
        sessão: conferir cada objeto carregado contra a lista seria quadrático."""
        self.exclude_lines(
            user_id, "income", [row.dedupe_key for row in rows if row.import_id is not None]
        )
        ids = [row.id for row in rows]
        for start in range(0, len(ids), KEY_QUERY_SIZE):
            self._session.execute(
                delete(IncomeEventRow)
                .where(
                    self._owned(IncomeEventRow, user_id),
                    IncomeEventRow.id.in_(ids[start : start + KEY_QUERY_SIZE]),
                )
                .execution_options(synchronize_session=False)
            )

    def exclude(self, user_id: uuid.UUID, row: IncomeEventRow) -> None:
        """Exclui um provento de arquivo e lembra a chave: importar de novo não o traz."""
        self._exclude(user_id, "income", row.dedupe_key)
        self.delete(user_id, row.id)

    def delete(self, user_id: uuid.UUID, event_id: uuid.UUID) -> None:
        self._session.execute(
            delete(IncomeEventRow).where(
                self._owned(IncomeEventRow, user_id), IncomeEventRow.id == event_id
            )
        )
