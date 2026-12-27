"""Ledger da carteira: compras, vendas, importações e conferências."""

import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    String,
    Uuid,
    bindparam,
    column,
    delete,
    exists,
    func,
    literal,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, distinct_on, insert

from carteira.adapters.persistence.models import (
    AssetGoalRow,
    AssetProfileRow,
    AssetSettingsRow,
    BrokerageNoteFeeRow,
    BrokerageNoteRow,
    CorporateEventRow,
    HoldingEntryRow,
    ImportExclusionRow,
    ImportRow,
    IncomeEventRow,
    IssueConfirmationRow,
    LoanExitRow,
    SubscriptionRightRow,
    TradeRow,
)
from carteira.adapters.persistence.repositories.assets import TickerAliasRepository
from carteira.adapters.persistence.repositories.base import (
    _EDITED_COLUMNS,
    _LOCK_SPACE,
    INSERT_BATCH_SIZE,
    KEY_QUERY_SIZE,
    _any_of,
    _PortfolioScoped,
    to_corporate_event,
    to_rights_move,
    to_trade,
)
from carteira.adapters.persistence.repositories.income import IncomeRepository
from carteira.adapters.persistence.repositories.notes import NOTE_SOURCE
from carteira.domain.ledger import (
    CorporateEvent,
    LedgerEntry,
    Trade,
)
from carteira.domain.money import Currency
from carteira.domain.portfolio.issues import LoanExit
from carteira.domain.portfolio.rights import RightsMove
from carteira.domain.ticker_alias import resolve


@dataclass(frozen=True, slots=True)
class NoteShare:
    """A nota de corretagem de uma negociação: o custo total foi rateado pelo valor de cada
    uma das `operations` operações (domain/brokerage.py, `apportion`)."""

    number: str
    trade_date: date
    costs: Decimal
    operations: int


class LedgerRepository(_PortfolioScoped):
    """Importações e lançamentos de um usuário."""

    def ticker_aliases(self, user_id: uuid.UUID) -> dict[str, str]:
        """Trocas de código da pessoa (ADR 0013)."""
        return TickerAliasRepository(self._session).mapping(user_id)

    def reapply_aliases(self, user_id: uuid.UUID, codes: Iterable[str]) -> None:
        """Linhas novas entram com o código digitado ou do arquivo; aqui passam para o
        código de hoje (o original fica em `ticker_before`, ADR 0013)."""
        aliases = TickerAliasRepository(self._session)
        mapping = aliases.mapping(user_id)
        wanted = set(codes) & set(mapping)
        if wanted:
            aliases.reapply(user_id, mapping, wanted)

    def for_portfolio(self, portfolio_id: uuid.UUID) -> "LedgerRepository":
        """O mesmo repositório (mesma sessão e transação) em outra carteira da pessoa."""
        return LedgerRepository(self._session, portfolio_id)

    def income(self) -> "IncomeRepository":
        """Os proventos da mesma carteira, na mesma sessão e transação (refazer por cota)."""
        return IncomeRepository(self._session, self._portfolio_id)

    def lock_user(self, user_id: uuid.UUID) -> None:
        """Serializa importações/exclusões do mesmo usuário até o fim da transação.

        Sem isso, duas importações simultâneas validariam o ledger sem ver uma à outra.
        """
        self._session.execute(select(func.pg_advisory_xact_lock(user_id.int % _LOCK_SPACE)))

    def find_import_by_hash(self, user_id: uuid.UUID, file_sha256: str) -> ImportRow | None:
        return self._session.scalar(
            select(ImportRow).where(
                self._owned(ImportRow, user_id), ImportRow.file_sha256 == file_sha256
            )
        )

    def get_import(self, user_id: uuid.UUID, import_id: uuid.UUID) -> ImportRow | None:
        return self._session.scalar(
            select(ImportRow).where(self._owned(ImportRow, user_id), ImportRow.id == import_id)
        )

    def list_imports(self, user_id: uuid.UUID) -> Sequence[ImportRow]:
        return self._session.scalars(
            select(ImportRow)
            .where(self._owned(ImportRow, user_id))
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
            portfolio_id=self._target,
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
        return self._saved_keys(TradeRow, user_id, keys, excluded="trade")

    def add_trades(
        self,
        user_id: uuid.UUID,
        import_id: uuid.UUID | None,
        trades: Sequence[tuple[Trade, str]],
        *,
        settlement_dates: bool = False,
    ) -> int:
        """Insere ignorando chaves já existentes (idempotente). Devolve quantas entraram.

        `settlement_dates`: as datas são de liquidação (extrato de Movimentação).
        """
        if not trades:
            return 0
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "import_id": import_id,
                "trade_date": trade.trade_date,
                "ticker": trade.ticker,
                "side": trade.side.value,
                "quantity": trade.quantity,
                "unit_price": trade.unit_price.amount,
                "fees": trade.fees.amount,
                "currency": trade.unit_price.currency.value,
                "dedupe_key": key,
                "is_settlement_date": settlement_dates,
                "institution": trade.institution,
            }
            for trade, key in trades
        ]
        inserted = 0
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = (
                insert(TradeRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
                .returning(TradeRow.id)
            )
            inserted += len(self._session.scalars(statement).all())
        return inserted

    def list_trades_flagged(self, user_id: uuid.UUID) -> list[tuple[Trade, bool]]:
        """Negociações com a marca de data de liquidação (para o IR mensal)."""
        return [(to_trade(row), row.is_settlement_date) for row in self.list_trade_rows(user_id)]

    def list_trades(self, user_id: uuid.UUID) -> list[Trade]:
        return [to_trade(row) for row in self.list_trade_rows(user_id)]

    def list_ledger(self, user_id: uuid.UUID) -> list[LedgerEntry]:
        """Negociações e eventos corporativos: tudo que deriva as posições."""
        return [*self.list_trades(user_id), *self._corporate_events(user_id)]

    def list_ledger_of(self, user_id: uuid.UUID, ticker: str) -> list[LedgerEntry]:
        """O ledger de um ativo só: os ativos não interferem entre si."""
        return self.list_ledger_of_tickers(user_id, [ticker])

    def list_ledger_of_tickers(
        self, user_id: uuid.UUID, tickers: Collection[str]
    ) -> list[LedgerEntry]:
        """O ledger de vários ativos em duas consultas (negociações e eventos), na mesma
        ordem de `list_ledger`: é o ledger inteiro sem os outros ativos. Vazio sem ativo.
        Os códigos vão num parâmetro só (`= ANY`), sem bater no limite de parâmetros."""
        wanted = sorted(set(tickers))
        if not wanted:
            return []
        rows = self._session.scalars(
            select(TradeRow)
            .where(self._owned(TradeRow, user_id), TradeRow.ticker == _any_of(wanted))
            .order_by(TradeRow.trade_date, TradeRow.created_at, TradeRow.id)
        ).all()
        return [*(to_trade(row) for row in rows), *self._corporate_events(user_id, wanted)]

    def tickers_of_import(self, user_id: uuid.UUID, import_id: uuid.UUID) -> set[str]:
        """Códigos das negociações e dos eventos de uma importação (o que desfazê-la mexe)."""
        trades = select(TradeRow.ticker).where(
            self._owned(TradeRow, user_id), TradeRow.import_id == import_id
        )
        events = select(CorporateEventRow.ticker).where(
            self._owned(CorporateEventRow, user_id), CorporateEventRow.import_id == import_id
        )
        return set(self._session.scalars(trades.union(events)).all())

    def count_of_import(self, user_id: uuid.UUID, import_id: uuid.UUID) -> int:
        """Quantas linhas da importação estão na carteira hoje, de todos os tipos."""
        tables = (
            TradeRow,
            CorporateEventRow,
            IncomeEventRow,
            HoldingEntryRow,
            SubscriptionRightRow,
        )
        return sum(
            self._session.scalar(
                select(func.count())
                .select_from(table)
                .where(table.user_id == user_id, table.import_id == import_id)
            )
            or 0
            for table in tables
        )

    def list_ledger_for_tax(
        self, user_id: uuid.UUID
    ) -> list[tuple[LedgerEntry, bool, Decimal | None]]:
        """O ledger com o que o IR mensal precisa em cada negociação: a marca de data de
        liquidação e, na venda com nota de corretagem aplicada, a parte dela no IRRF."""
        noted = self._session.execute(
            select(BrokerageNoteFeeRow.trade_id, BrokerageNoteFeeRow.withheld).where(
                self._owned(BrokerageNoteFeeRow, user_id),
                BrokerageNoteFeeRow.withheld.is_not(None),
            )
        )
        held = {row.trade_id: row.withheld for row in noted}
        trades = [
            (to_trade(row), row.is_settlement_date, held.get(row.id))
            for row in self.list_trade_rows(user_id)
        ]
        return [*trades, *((event, False, None) for event in self._corporate_events(user_id))]

    def _corporate_events(
        self, user_id: uuid.UUID, tickers: Collection[str] | None = None
    ) -> list[CorporateEvent]:
        wanted = [self._owned(CorporateEventRow, user_id)]
        if tickers is not None:
            wanted.append(CorporateEventRow.ticker == _any_of(tickers))
        rows = self._session.scalars(
            select(CorporateEventRow)
            .where(*wanted)
            .order_by(
                CorporateEventRow.event_date, CorporateEventRow.created_at, CorporateEventRow.id
            )
        ).all()
        return [to_corporate_event(row) for row in rows]

    def note_shares(
        self, user_id: uuid.UUID, trade_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, NoteShare]:
        """A nota de corretagem aplicada em cada negociação: número, pregão, custo total da
        nota e em quantas operações ele foi rateado (histórico do ativo)."""
        if not trade_ids:
            return {}
        operations = (
            select(BrokerageNoteFeeRow.note_id, func.count().label("operations"))
            .where(self._owned(BrokerageNoteFeeRow, user_id))
            .group_by(BrokerageNoteFeeRow.note_id)
            .subquery()
        )
        rows = self._session.execute(
            select(
                BrokerageNoteFeeRow.trade_id,
                BrokerageNoteRow.number,
                BrokerageNoteRow.trade_date,
                BrokerageNoteRow.costs,
                operations.c.operations,
            )
            .join(BrokerageNoteRow, BrokerageNoteRow.id == BrokerageNoteFeeRow.note_id)
            .join(operations, operations.c.note_id == BrokerageNoteFeeRow.note_id)
            .where(
                self._owned(BrokerageNoteFeeRow, user_id),
                self._owned(BrokerageNoteRow, user_id),
                BrokerageNoteFeeRow.trade_id.in_(list(trade_ids)),
            )
        )
        return {
            row.trade_id: NoteShare(row.number, row.trade_date, row.costs, int(row.operations))
            for row in rows
        }

    def list_trades_with_source(
        self, user_id: uuid.UUID, *, ticker: str | None = None
    ) -> list[tuple[uuid.UUID, Trade, str | None]]:
        """Negociações com id e a fonte da importação (`None` = lançada à mão;
        `NOTE_SOURCE` = criada por uma nota de corretagem, ADR 0028); com `ticker`, só as
        daquele ativo (histórico do ativo)."""
        query = (
            select(TradeRow, ImportRow.source, BrokerageNoteFeeRow.is_created)
            .outerjoin(ImportRow, ImportRow.id == TradeRow.import_id)
            .outerjoin(BrokerageNoteFeeRow, BrokerageNoteFeeRow.trade_id == TradeRow.id)
            .where(self._owned(TradeRow, user_id))
            .order_by(TradeRow.trade_date, TradeRow.created_at, TradeRow.id)
        )
        if ticker is not None:
            query = query.where(TradeRow.ticker == ticker)
        rows = self._session.execute(query).all()
        return [
            (row.id, to_trade(row), NOTE_SOURCE if created else source)
            for row, source, created in rows
        ]

    def adopt_note_trades(self, user_id: uuid.UUID, trade_ids: Collection[uuid.UUID]) -> None:
        """Lançamentos criados por nota que outra fonte (Excel da B3) confirmou: passam a ser
        dela, e desfazer a nota só volta as taxas e a data, sem apagá-los (ADR 0028)."""
        if not trade_ids:
            return
        self._session.execute(
            update(BrokerageNoteFeeRow)
            .where(
                self._owned(BrokerageNoteFeeRow, user_id),
                BrokerageNoteFeeRow.trade_id.in_(list(trade_ids)),
            )
            .values(is_created=False)
        )

    def retime_trade(
        self, user_id: uuid.UUID, trade_id: uuid.UUID, trade_date: date, fees: Decimal
    ) -> None:
        """Data do pregão (e custos) no lugar da data de liquidação de um negócio salvo.

        A `dedupe_key` não muda: reimportar o extrato continua reconhecendo o negócio.
        Taxas gravadas por uma nota de corretagem valem mais que as da outra fonte; desfazer
        a nota depois volta ao que essa fonte trouxe (o pregão que ela confirmou fica).
        """
        row = self.get_trade(user_id, trade_id)
        # Linha que a pessoa corrigiu: a correção vale (a outra fonte só não duplica).
        if row is None or row.edited_at is not None:
            return
        row.trade_date = trade_date
        row.is_settlement_date = False
        noted = self._session.scalar(
            select(BrokerageNoteFeeRow).where(
                self._owned(BrokerageNoteFeeRow, user_id),
                BrokerageNoteFeeRow.trade_id == trade_id,
            )
        )
        if noted is None:
            row.fees = fees
            return
        noted.previous_date = noted.applied_date = trade_date
        noted.previous_is_settlement = False
        noted.previous_fees = fees

    def confirmations(self, user_id: uuid.UUID) -> dict[tuple[str, uuid.UUID], str]:
        """Avisos confirmados pela pessoa nesta carteira: (tipo, id) → impressão."""
        rows = self._session.execute(
            select(
                IssueConfirmationRow.kind,
                IssueConfirmationRow.ref_id,
                IssueConfirmationRow.fingerprint,
            ).where(self._owned(IssueConfirmationRow, user_id))
        )
        return {(row.kind, row.ref_id): row.fingerprint for row in rows}

    def confirmation_rows(self, user_id: uuid.UUID) -> Sequence[IssueConfirmationRow]:
        return self._session.scalars(
            select(IssueConfirmationRow)
            .where(self._owned(IssueConfirmationRow, user_id))
            .order_by(IssueConfirmationRow.created_at, IssueConfirmationRow.id)
        ).all()

    def owns_issue_ref(self, user_id: uuid.UUID, *, income: bool, ref_id: uuid.UUID) -> bool:
        """A negociação (ou o provento) existe nesta carteira da pessoa."""
        if income:
            found = self._session.scalar(
                select(IncomeEventRow.id).where(
                    self._owned(IncomeEventRow, user_id), IncomeEventRow.id == ref_id
                )
            )
        else:
            found = self._session.scalar(
                select(TradeRow.id).where(self._owned(TradeRow, user_id), TradeRow.id == ref_id)
            )
        return found is not None

    def confirm_issue(
        self, user_id: uuid.UUID, kind: str, ref_id: uuid.UUID, fingerprint: str
    ) -> None:
        statement = insert(IssueConfirmationRow).values(
            id=uuid.uuid4(),
            user_id=user_id,
            portfolio_id=self._target,
            kind=kind,
            ref_id=ref_id,
            fingerprint=fingerprint,
        )
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["portfolio_id", "kind", "ref_id"],
                set_={"fingerprint": statement.excluded.fingerprint, "updated_at": func.now()},
            )
        )

    def clear_confirmations(self, user_id: uuid.UUID) -> int:
        """Desfaz todas as confirmações desta carteira (os avisos voltam)."""
        result = self._session.execute(
            delete(IssueConfirmationRow).where(self._owned(IssueConfirmationRow, user_id))
        )
        return result.rowcount or 0  # type: ignore[attr-defined]

    def last_b3_import(self, user_id: uuid.UUID) -> datetime | None:
        """Quando entrou o último arquivo da B3, em qualquer carteira da pessoa."""
        return self._session.scalar(
            select(func.max(ImportRow.created_at)).where(
                ImportRow.user_id == user_id, ImportRow.source.startswith("b3_")
            )
        )

    def loan_exit_rows(self, user_id: uuid.UUID) -> Sequence[LoanExitRow]:
        return self._session.scalars(
            select(LoanExitRow)
            .where(self._owned(LoanExitRow, user_id))
            .order_by(LoanExitRow.exit_date, LoanExitRow.id)
        ).all()

    def list_loan_exits(self, user_id: uuid.UUID) -> list[LoanExit]:
        """Saídas de empréstimo sem volta conhecida, pelo código de hoje (ADR 0013)."""
        rows = self.loan_exit_rows(user_id)
        if not rows:
            return []
        mapping = TickerAliasRepository(self._session).mapping(user_id)
        return [LoanExit(row.exit_date, resolve(mapping, row.ticker), row.quantity) for row in rows]

    def count_loan_exits(self, user_id: uuid.UUID) -> int:
        """Para o teto: conta a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count()).select_from(LoanExitRow).where(LoanExitRow.user_id == user_id)
            )
            or 0
        )

    def add_loan_exits(
        self, user_id: uuid.UUID, import_id: uuid.UUID, exits: Sequence[tuple[LoanExit, str]]
    ) -> int:
        """(saída, chave); ignora as que já existem nesta carteira. Devolve as novas."""
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "import_id": import_id,
                "exit_date": out.day,
                "ticker": out.ticker,
                "quantity": out.quantity,
                "dedupe_key": key,
            }
            for out, key in exits
        ]
        inserted = 0
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = (
                insert(LoanExitRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
                .returning(LoanExitRow.id)
            )
            inserted += len(self._session.scalars(statement).all())
        return inserted

    def list_rights_for_tax(self, user_id: uuid.UUID) -> list[RightsMove]:
        """Movimentos de direitos e recibos desta carteira, para a venda de direitos no IR
        mensal (caso direitos-001); mesma ordem da posição de direitos."""
        rows = self._session.scalars(
            select(SubscriptionRightRow)
            .where(self._owned(SubscriptionRightRow, user_id))
            .order_by(
                SubscriptionRightRow.move_date,
                SubscriptionRightRow.created_at,
                SubscriptionRightRow.id,
            )
        ).all()
        return [to_rights_move(row) for row in rows]

    def list_trade_rows(self, user_id: uuid.UUID) -> Sequence[TradeRow]:
        """Lançamentos como estão gravados (com id e importação), para a exportação."""
        return self._session.scalars(
            select(TradeRow)
            .where(self._owned(TradeRow, user_id))
            .order_by(TradeRow.trade_date, TradeRow.created_at, TradeRow.id)
        ).all()

    def trade_rows_on(self, user_id: uuid.UUID, days: Collection[date]) -> Sequence[TradeRow]:
        """Negociações em reais nesses dias, para casar com as notas de corretagem."""
        return self._session.scalars(
            select(TradeRow)
            .where(
                self._owned(TradeRow, user_id),
                TradeRow.trade_date.in_(days),
                TradeRow.currency == Currency.BRL.value,
            )
            .order_by(TradeRow.trade_date, TradeRow.created_at, TradeRow.id)
        ).all()

    def add_trade(self, user_id: uuid.UUID, trade: Trade, dedupe_key: str) -> uuid.UUID:
        """Lançamento manual (sem importação); a chave já vem livre (usuário travado)."""
        row = TradeRow(
            user_id=user_id,
            portfolio_id=self._target,
            import_id=None,
            trade_date=trade.trade_date,
            ticker=trade.ticker,
            side=trade.side.value,
            quantity=trade.quantity,
            unit_price=trade.unit_price.amount,
            fees=trade.fees.amount,
            currency=trade.unit_price.currency.value,
            dedupe_key=dedupe_key,
            institution=trade.institution,
        )
        self._session.add(row)
        self._session.flush()
        return row.id

    def accept_shortfall(self, user_id: uuid.UUID, trade_ids: Collection[uuid.UUID]) -> None:
        """Vendas maiores que a posição que a pessoa quis lançar para corrigir depois."""
        if not trade_ids:
            return
        self._session.execute(
            update(TradeRow)
            .where(self._owned(TradeRow, user_id), TradeRow.id.in_(list(trade_ids)))
            .values(is_shortfall_accepted=True)
        )

    def fill_institutions(
        self,
        user_id: uuid.UUID,
        *,
        by_key: Mapping[str, str | None] | None = None,
        by_id: Mapping[uuid.UUID, str | None] | None = None,
    ) -> int:
        """Corretora do arquivo nos lançamentos salvos que ainda não têm nenhuma (a que a
        pessoa pôs fica). Devolve quantos ganharam."""
        keys = {key: name for key, name in (by_key or {}).items() if name}
        ids = {ref: name for ref, name in (by_id or {}).items() if name}
        filled = 0
        for is_ref, refs, kind, names in (
            (TradeRow.dedupe_key, list(keys), String(), list(keys.values())),
            (TradeRow.id, list(ids), Uuid(), list(ids.values())),
        ):
            if not refs:
                continue
            # Um comando só, com duas listas: não cresce com o número de corretoras do arquivo.
            pairs = (
                func.unnest(literal(refs, ARRAY(kind)), literal(names, ARRAY(String)))
                .table_valued(column("ref", kind), column("name", String), name="file_rows")
                .render_derived()
            )
            result = self._session.execute(
                update(TradeRow)
                .where(
                    self._owned(TradeRow, user_id),
                    TradeRow.institution.is_(None),
                    is_ref == pairs.c.ref,
                )
                .values(institution=pairs.c.name, updated_at=func.now())
                .execution_options(synchronize_session=False)
            )
            filled += int(result.rowcount)  # type: ignore[attr-defined]  # CursorResult
        return filled

    def set_institution(
        self, user_id: uuid.UUID, trade_ids: Collection[uuid.UUID], institution: str | None
    ) -> int:
        """A mesma corretora em vários lançamentos desta carteira. Devolve quantos são."""
        result = self._session.execute(
            update(TradeRow)
            .where(self._owned(TradeRow, user_id), TradeRow.id.in_(list(trade_ids)))
            .values(institution=institution, updated_at=func.now())
            .execution_options(synchronize_session=False)
        )
        return int(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def currency_of(self, user_id: uuid.UUID, ticker: str) -> Currency | None:
        """Moeda do ativo pelo lançamento mais recente; `None` se nunca foi negociado.

        Considera os eventos também: uma subscrição pode abrir a posição.
        """
        currency = self._session.scalar(
            select(TradeRow.currency)
            .where(self._owned(TradeRow, user_id), TradeRow.ticker == ticker)
            .order_by(TradeRow.trade_date.desc(), TradeRow.created_at.desc())
            .limit(1)
        ) or self._session.scalar(
            select(CorporateEventRow.currency)
            .where(self._owned(CorporateEventRow, user_id), CorporateEventRow.ticker == ticker)
            .order_by(CorporateEventRow.event_date.desc(), CorporateEventRow.created_at.desc())
            .limit(1)
        )
        return Currency(currency) if currency is not None else None

    def currencies_of(self, user_id: uuid.UUID, tickers: Iterable[str]) -> dict[str, Currency]:
        """`currency_of` de vários ativos em duas consultas (negócios, depois eventos)."""
        wanted = sorted(set(tickers))
        if not wanted:
            return {}
        result: dict[str, Currency] = {}
        trades = self._session.execute(
            select(TradeRow.ticker, TradeRow.currency)
            .where(self._owned(TradeRow, user_id), TradeRow.ticker == _any_of(wanted))
            .ext(distinct_on(TradeRow.ticker))
            .order_by(TradeRow.ticker, TradeRow.trade_date.desc(), TradeRow.created_at.desc())
        )
        for ticker, currency in trades:
            result[ticker] = Currency(currency)
        missing = [ticker for ticker in wanted if ticker not in result]
        if missing:
            events = self._session.execute(
                select(CorporateEventRow.ticker, CorporateEventRow.currency)
                .where(
                    self._owned(CorporateEventRow, user_id), CorporateEventRow.ticker.in_(missing)
                )
                .ext(distinct_on(CorporateEventRow.ticker))
                .order_by(
                    CorporateEventRow.ticker,
                    CorporateEventRow.event_date.desc(),
                    CorporateEventRow.created_at.desc(),
                )
            )
            for ticker, currency in events:
                result[ticker] = Currency(currency)
        return result

    def drop_orphan_asset_settings(self, user_id: uuid.UUID) -> list[str]:
        """Apaga preço teto e metas de ativos que saíram do histórico (sem negócio nem evento)
        e devolve os tickers apagados, em ordem.

        Chamado no fim de desfazer importação e de excluir/editar lançamento ou evento.
        """
        dropped = self._session.scalars(
            delete(AssetSettingsRow)
            .where(
                self._owned(AssetSettingsRow, user_id),
                ~exists().where(
                    self._owned(TradeRow, user_id), TradeRow.ticker == AssetSettingsRow.ticker
                ),
                ~exists().where(
                    self._owned(CorporateEventRow, user_id),
                    CorporateEventRow.ticker == AssetSettingsRow.ticker,
                ),
            )
            .returning(AssetSettingsRow.ticker)
        )
        return sorted(dropped)

    def drop_orphan_asset_goals(self, user_id: uuid.UUID) -> list[str]:
        """Como o preço teto: metas de ativos que saíram do histórico desta carteira."""
        dropped = self._session.scalars(
            delete(AssetGoalRow)
            .where(
                self._owned(AssetGoalRow, user_id),
                ~exists().where(
                    self._owned(TradeRow, user_id), TradeRow.ticker == AssetGoalRow.ticker
                ),
                ~exists().where(
                    self._owned(CorporateEventRow, user_id),
                    CorporateEventRow.ticker == AssetGoalRow.ticker,
                ),
            )
            .returning(AssetGoalRow.ticker)
        )
        return sorted(set(dropped))

    def drop_orphan_profiles(self, user_id: uuid.UUID) -> list[str]:
        """Cadastro (setor, segmento, gestora) de ativos que não estão em nenhuma carteira
        da pessoa: o cadastro é por pessoa, então olha todas as carteiras."""
        dropped = self._session.scalars(
            delete(AssetProfileRow)
            .where(
                AssetProfileRow.user_id == user_id,
                ~exists().where(
                    TradeRow.user_id == user_id, TradeRow.ticker == AssetProfileRow.ticker
                ),
                ~exists().where(
                    CorporateEventRow.user_id == user_id,
                    CorporateEventRow.ticker == AssetProfileRow.ticker,
                ),
            )
            .returning(AssetProfileRow.ticker)
        )
        return sorted(dropped)

    def count_trades(self, user_id: uuid.UUID) -> int:
        """Para o teto (`application/limits.py`): conta a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count()).select_from(TradeRow).where(TradeRow.user_id == user_id)
            )
            or 0
        )

    def get_trade(self, user_id: uuid.UUID, trade_id: uuid.UUID) -> TradeRow | None:
        return self._session.scalar(
            select(TradeRow).where(self._owned(TradeRow, user_id), TradeRow.id == trade_id)
        )

    def delete_trade(self, user_id: uuid.UUID, trade_id: uuid.UUID) -> None:
        self._session.execute(
            delete(TradeRow).where(self._owned(TradeRow, user_id), TradeRow.id == trade_id)
        )

    def forget_withholding(self, user_id: uuid.UUID, trade_ids: Sequence[uuid.UUID]) -> None:
        """Vendas que mudaram: a parte delas no IRRF da nota não vale mais (volta a estimar)."""
        if not trade_ids:
            return
        self._session.execute(
            update(BrokerageNoteFeeRow)
            .where(
                self._owned(BrokerageNoteFeeRow, user_id),
                BrokerageNoteFeeRow.trade_id.in_(trade_ids),
            )
            .values(withheld=None)
            .execution_options(synchronize_session="fetch")
        )

    def release_keys(self, user_id: uuid.UUID, rows: Sequence[TradeRow]) -> None:
        """Solta as chaves de lançamentos manuais que vão mudar (chave provisória): as novas
        saem como se as antigas não existissem, sem bater no UNIQUE."""
        if not rows:
            return
        self._session.execute(
            update(TradeRow)
            .where(self._owned(TradeRow, user_id), TradeRow.id.in_([row.id for row in rows]))
            .values(dedupe_key=func.concat("editing:", TradeRow.id))
            .execution_options(synchronize_session=False)
        )

    def edit_trades(
        self, user_id: uuid.UUID, edits: Sequence[tuple[TradeRow, Trade, str | None]]
    ) -> None:
        """Corrige lançamentos no lugar (mesmo id), num lote só. O do arquivo (chave `None`)
        mantém importação e chave: reimportar acha a linha e não traz a versão do arquivo de
        volta. O manual recebe a chave dos campos novos. `trade.ticker` é o código original
        (troca de código: `reapply_aliases` depois). Data nova vale como pregão."""
        if not edits:
            return
        now = datetime.now(UTC)
        table = TradeRow.__table__
        statement = (
            update(TradeRow)
            .where(self._owned(TradeRow, user_id), table.c.id == bindparam("row_id"))
            .values(
                {
                    name: bindparam(f"new_{name}", type_=table.c[name].type)
                    for name in _EDITED_COLUMNS
                }
            )
            .execution_options(synchronize_session=False)
        )
        values = [
            {
                "row_id": row.id,
                "new_trade_date": trade.trade_date,
                "new_ticker": trade.ticker,
                "new_ticker_before": None,
                "new_side": trade.side.value,
                "new_quantity": trade.quantity,
                "new_unit_price": trade.unit_price.amount,
                "new_fees": trade.fees.amount,
                "new_currency": trade.unit_price.currency.value,
                "new_dedupe_key": new_key or row.dedupe_key,
                "new_edited_at": row.edited_at if new_key else now,
                "new_is_settlement_date": row.is_settlement_date
                and trade.trade_date == row.trade_date,
                "new_institution": trade.institution,
                "new_is_shortfall_accepted": trade.accepts_shortfall,
                "new_updated_at": now,
            }
            for row, trade, new_key in edits
        ]
        self._session.connection().execute(statement, values)
        # O ledger relido logo depois (`build_portfolio`) vê os valores novos.
        for row, _, _ in edits:
            self._session.expire(row)

    def delete_trades(self, user_id: uuid.UUID, rows: Sequence[TradeRow]) -> None:
        """Exclui vários de uma vez; os de arquivo deixam a chave lembrada. Sem sincronizar a
        sessão: conferir cada objeto carregado contra a lista seria quadrático."""
        self.exclude_lines(
            user_id, "trade", [row.dedupe_key for row in rows if row.import_id is not None]
        )
        ids = [row.id for row in rows]
        for start in range(0, len(ids), KEY_QUERY_SIZE):
            self._session.execute(
                delete(TradeRow)
                .where(
                    self._owned(TradeRow, user_id),
                    TradeRow.id.in_(ids[start : start + KEY_QUERY_SIZE]),
                )
                .execution_options(synchronize_session=False)
            )

    def exclude_trade(self, user_id: uuid.UUID, row: TradeRow) -> None:
        """Exclui uma linha de arquivo e lembra a chave: importar de novo não a traz."""
        self._exclude(user_id, "trade", row.dedupe_key)
        self.delete_trade(user_id, row.id)

    def list_exclusions(self, user_id: uuid.UUID) -> Sequence[ImportExclusionRow]:
        """Para a exportação LGPD: carteira, tipo e chave de cada linha excluída."""
        return self._session.scalars(
            select(ImportExclusionRow)
            .where(self._owned(ImportExclusionRow, user_id))
            .order_by(ImportExclusionRow.created_at, ImportExclusionRow.dedupe_key)
        ).all()

    def delete_import(self, user_id: uuid.UUID, import_id: uuid.UUID) -> None:
        self._session.execute(
            delete(TradeRow).where(self._owned(TradeRow, user_id), TradeRow.import_id == import_id)
        )
        self._session.execute(
            delete(ImportRow).where(self._owned(ImportRow, user_id), ImportRow.id == import_id)
        )
        # Os negócios levaram junto o registro do que as notas mudaram (cascata): nota sem
        # nenhum negócio aplicado não serve mais e não deve ficar na lista com "0 lançamentos".
        self._session.execute(
            delete(BrokerageNoteRow).where(
                self._owned(BrokerageNoteRow, user_id),
                ~exists().where(BrokerageNoteFeeRow.note_id == BrokerageNoteRow.id),
            )
        )
