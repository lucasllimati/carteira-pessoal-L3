"""Repositórios: toda consulta a dado de usuário filtra por `user_id` aqui (regra sql.md)."""

import logging
import uuid
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    ColumnElement,
    String,
    Uuid,
    and_,
    any_,
    bindparam,
    case,
    column,
    delete,
    exists,
    func,
    literal,
    or_,
    select,
    text,
    tuple_,
    update,
    values,
)
from sqlalchemy.dialects.postgresql import ARRAY, distinct_on, insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, aliased, sessionmaker

from carteira.adapters.persistence.db import Base, transaction
from carteira.adapters.persistence.models import (
    AllocationTargetRow,
    AssetClassRow,
    AssetGoalRow,
    AssetGroupRow,
    AssetProfileRow,
    AssetSettingsRow,
    AuditEventRow,
    BrokerageNoteFeeRow,
    BrokerageNoteRow,
    ConcentrationLimitRow,
    ContributionPlanRow,
    CorporateEventRow,
    CustomClassRow,
    CustomClassTargetRow,
    DarfPaymentRow,
    FinanceAccountRow,
    FinancialGoalRow,
    HoldingEntryRow,
    HoldingRow,
    ImportExclusionRow,
    ImportRow,
    IncomeAnnouncementRow,
    IncomeAutoDismissalRow,
    IncomeEventRow,
    IndexRateRow,
    InviteRow,
    IssueConfirmationRow,
    JcpApprovalRow,
    LendingSettlementRow,
    LoginChallengeRow,
    NoteTitleRow,
    ObjectiveRow,
    PasswordResetTokenRow,
    PortfolioRow,
    PriceCoverageRow,
    PriceHistoryRow,
    RebalanceReminderRow,
    RecoveryCodeRow,
    ReserveGoalRow,
    SessionRow,
    SimulatorScenarioRow,
    SubscriptionRightRow,
    TaxOpeningLossRow,
    TickerAliasRow,
    TradeRow,
    UserRow,
    UserTotpRow,
    WatchlistItemRow,
)
from carteira.adapters.persistence.trash import keep_deleted
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_auto import Announcement, RealIncome
from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Trade,
    TradeSide,
)
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.rights import RightsMove, RightsMoveKind
from carteira.domain.ticker_alias import resolve

logger = logging.getLogger(__name__)

MAIN_PORTFOLIO_NAME = "Carteira principal"
# Fonte dos lançamentos que uma nota de corretagem criou (ADR 0028).
NOTE_SOURCE = "brokerage_note"


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_email(self, email: str) -> UserRow | None:
        return self._session.scalar(select(UserRow).where(UserRow.email == email))

    def get(self, user_id: uuid.UUID) -> UserRow | None:
        return self._session.get(UserRow, user_id)

    def add(self, email: str, password_hash: str) -> UserRow | None:
        """Cria a conta já com a "Carteira principal"; None se o e-mail já existir.

        A principal nasce junto (mesmo savepoint): ninguém existe sem ela, que é a
        carteira padrão dos pedidos e a do imposto (ADR 0009).
        """
        row = UserRow(email=email, password_hash=password_hash)
        try:
            with self._session.begin_nested():
                self._session.add(row)
                self._session.flush()
                self._session.add(
                    PortfolioRow(user_id=row.id, name=MAIN_PORTFOLIO_NAME, is_main=True)
                )
                self._session.flush()
        except IntegrityError:
            return None
        return row

    def ensure_data_key(self, user_id: uuid.UUID, new_key: bytes) -> bytes:
        """Chave de dados embrulhada da pessoa; grava `new_key` só se ainda não houver.

        `UPDATE ... WHERE data_key IS NULL` e releitura: duas requisições ao mesmo tempo
        acabam usando a mesma chave. A releitura é `FOR SHARE` até o fim da transação: a
        troca da chave mestra (`FOR UPDATE`) espera os pedidos em andamento, e os que
        chegam depois leem a chave nova (e falham fechados se a API ainda tem a antiga).
        """
        self._session.execute(
            update(UserRow)
            .where(UserRow.id == user_id, UserRow.data_key.is_(None))
            .values(data_key=new_key)
        )
        key = self._session.scalar(
            select(UserRow.data_key).where(UserRow.id == user_id).with_for_update(read=True)
        )
        if key is None:  # pragma: no cover - a linha da pessoa sempre existe aqui
            raise LookupError("user")
        return key

    def set_password_hash(self, user_id: uuid.UUID, password_hash: str) -> None:
        self._session.execute(
            update(UserRow).where(UserRow.id == user_id).values(password_hash=password_hash)
        )

    def count(self) -> int:
        return self._session.scalar(select(func.count()).select_from(UserRow)) or 0

    def delete(self, user_id: uuid.UUID) -> None:
        """Apaga a conta; o `ON DELETE CASCADE` leva sessões, importações e lançamentos."""
        self._session.execute(delete(UserRow).where(UserRow.id == user_id))


class SessionRepository:
    def __init__(self, session: Session, *, device: str | None = None) -> None:
        self._session = session
        self._device = device  # rótulo do aparelho das sessões que este pedido abrir

    def add(self, user_id: uuid.UUID, token_hash: str, expires_at: datetime) -> None:
        self._session.add(
            SessionRow(
                token_hash=token_hash, user_id=user_id, expires_at=expires_at, device=self._device
            )
        )
        self._session.flush()

    def find(self, token_hash: str, now: datetime) -> SessionRow | None:
        return self._session.scalar(
            select(SessionRow).where(
                SessionRow.token_hash == token_hash, SessionRow.expires_at > now
            )
        )

    def touch(
        self, token_hash: str, *, now: datetime, unseen_since: datetime, expires_at: datetime
    ) -> None:
        """Anota o uso e renova o prazo, só se ninguém anotou depois de `unseen_since`
        (pedidos simultâneos) e se a sessão ainda vale (uma encerrada nunca volta)."""
        self._session.execute(
            update(SessionRow)
            .where(
                SessionRow.token_hash == token_hash,
                SessionRow.last_seen_at <= unseen_since,
                SessionRow.expires_at > now,
            )
            .values(last_seen_at=now, expires_at=expires_at)
        )

    def remove(self, token_hash: str) -> None:
        self._session.execute(delete(SessionRow).where(SessionRow.token_hash == token_hash))

    def remove_expired(self, now: datetime) -> int:
        gone = self._session.execute(delete(SessionRow).where(SessionRow.expires_at <= now))
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def list_active(self, user_id: uuid.UUID, now: datetime) -> Sequence[SessionRow]:
        return self._session.scalars(
            select(SessionRow)
            .where(SessionRow.user_id == user_id, SessionRow.expires_at > now)
            .order_by(SessionRow.last_seen_at.desc(), SessionRow.id)
        ).all()

    def remove_one(self, user_id: uuid.UUID, session_id: uuid.UUID, *, keep_hash: str) -> bool:
        """Encerra uma sessão da pessoa, menos a atual. `False`: não existe (ou é de outra)."""
        removed = self._session.scalar(
            delete(SessionRow)
            .where(
                SessionRow.user_id == user_id,
                SessionRow.id == session_id,
                SessionRow.token_hash != keep_hash,
            )
            .returning(SessionRow.id)
        )
        return removed is not None

    def remove_all(self, user_id: uuid.UUID) -> int:
        """Encerra todas as sessões da pessoa (redefinição de senha). Devolve quantas."""
        removed = self._session.scalars(
            delete(SessionRow).where(SessionRow.user_id == user_id).returning(SessionRow.user_id)
        ).all()
        return len(removed)

    def remove_all_except(self, user_id: uuid.UUID, keep_token_hash: str) -> int:
        """Encerra as outras sessões do usuário. Devolve quantas existiam."""
        removed = self._session.scalars(
            delete(SessionRow)
            .where(SessionRow.user_id == user_id, SessionRow.token_hash != keep_token_hash)
            .returning(SessionRow.token_hash)
        ).all()
        return len(removed)


class PasswordResetRepository:
    """Links de redefinição de senha (só o SHA-256 do token; uso único)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def replace(self, user_id: uuid.UUID, token_hash: str, expires_at: datetime) -> None:
        """Grava o link novo e apaga os anteriores da pessoa: só o último vale."""
        self._session.execute(
            delete(PasswordResetTokenRow).where(PasswordResetTokenRow.user_id == user_id)
        )
        self._session.add(
            PasswordResetTokenRow(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
        )
        self._session.flush()

    def remove_expired(self, now: datetime) -> int:
        """Apaga os links vencidos ou já usados (o token em si nunca foi gravado)."""
        gone = self._session.execute(
            delete(PasswordResetTokenRow).where(
                (PasswordResetTokenRow.expires_at <= now)
                | PasswordResetTokenRow.used_at.is_not(None)
            )
        )
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def remove_for(self, user_id: uuid.UUID) -> None:
        """Cancela os links pendentes da pessoa (ela trocou a senha logada)."""
        self._session.execute(
            delete(PasswordResetTokenRow).where(PasswordResetTokenRow.user_id == user_id)
        )

    def consume(self, token_hash: str, now: datetime) -> uuid.UUID | None:
        """Marca o link como usado e devolve a pessoa; None se não existe, venceu ou já foi
        usado. Um `UPDATE ... RETURNING` só: dois pedidos ao mesmo tempo não usam o mesmo."""
        return self._session.scalar(
            update(PasswordResetTokenRow)
            .where(
                PasswordResetTokenRow.token_hash == token_hash,
                PasswordResetTokenRow.used_at.is_(None),
                PasswordResetTokenRow.expires_at > now,
            )
            .values(used_at=now)
            .returning(PasswordResetTokenRow.user_id)
        )


class InviteRepository:
    """Convites de cadastro (só o SHA-256 do token; uso único)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, token_hash: str, expires_at: datetime) -> None:
        self._session.add(InviteRow(token_hash=token_hash, expires_at=expires_at))
        self._session.flush()

    def consume(self, token_hash: str, now: datetime) -> bool:
        """Gasta o convite; False se não existe, venceu ou já foi usado. Um `UPDATE ...
        RETURNING` só: dois cadastros ao mesmo tempo não usam o mesmo convite."""
        used = self._session.scalar(
            update(InviteRow)
            .where(
                InviteRow.token_hash == token_hash,
                InviteRow.used_at.is_(None),
                InviteRow.expires_at > now,
            )
            .values(used_at=now)
            .returning(InviteRow.token_hash)
        )
        return used is not None

    def remove_old(self, before: datetime) -> int:
        """Apaga convites usados ou vencidos há tempo (`before` = limite de idade)."""
        gone = self._session.execute(
            delete(InviteRow).where(
                (InviteRow.expires_at <= before) | (InviteRow.used_at <= before)
            )
        )
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def list_all(self) -> Sequence[InviteRow]:
        """Todos os convites, do mais novo ao mais antigo (só hash, datas e uso)."""
        return self._session.scalars(select(InviteRow).order_by(InviteRow.created_at.desc())).all()

    def revoke(self, prefix: str) -> int:
        """Apaga o convite ainda não usado cujo hash começa com `prefix`. Prefixo curto ou
        que case com mais de um não apaga nada (devolve 0 ou o excesso, sem mexer)."""
        like = InviteRow.token_hash.startswith(prefix, autoescape=True)
        pending = InviteRow.used_at.is_(None)
        matches = self._session.scalars(select(InviteRow.token_hash).where(like, pending)).all()
        if len(matches) != 1:
            return len(matches) if len(matches) > 1 else 0
        gone = self._session.execute(
            delete(InviteRow).where(InviteRow.token_hash == matches[0], pending)
        )
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult


_LOCK_SPACE = 2**63 - 1  # chave do advisory lock precisa caber em bigint
# Chaves por consulta `IN`: cada uma é um parâmetro e o Postgres aceita até 65.535.
KEY_QUERY_SIZE = 20_000
EXCLUSION_INSERT_SIZE = 5_000
_EDITED_COLUMNS = (
    "trade_date",
    "ticker",
    "ticker_before",
    "side",
    "quantity",
    "unit_price",
    "fees",
    "currency",
    "dedupe_key",
    "edited_at",
    "is_settlement_date",
    "institution",
    "is_shortfall_accepted",
    "updated_at",
)
_EDITED_INCOME_COLUMNS = (
    "ticker",
    "ticker_before",
    "kind",
    "pay_date",
    "ex_date",
    "quantity",
    "amount",
    "currency",
    "per_share",
    "gross_amount",
    "reimbursement",
    "dedupe_key",
    "edited_at",
    "updated_at",
)
MAX_STORED_MONEY = Decimal(10) ** 18  # NUMERIC(20,2)
INSERT_BATCH_SIZE = 1000  # 11 parâmetros por linha; o Postgres aceita até 65.535


_ScopedTable = (
    type[ImportRow]
    | type[TradeRow]
    | type[AllocationTargetRow]
    | type[CustomClassTargetRow]
    | type[AssetSettingsRow]
    | type[AssetGoalRow]
    | type[ContributionPlanRow]
    | type[IncomeEventRow]
    | type[IncomeAutoDismissalRow]
    | type[IncomeAnnouncementRow]
    | type[ImportExclusionRow]
    | type[BrokerageNoteRow]
    | type[LendingSettlementRow]
    | type[BrokerageNoteFeeRow]
    | type[CorporateEventRow]
    | type[HoldingRow]
    | type[HoldingEntryRow]
    | type[SubscriptionRightRow]
    | type[IssueConfirmationRow]
)

# As tabelas cujas linhas vêm de arquivo e têm chave contra repetição.
_KeyedTable = (
    type[TradeRow] | type[IncomeEventRow] | type[CorporateEventRow] | type[SubscriptionRightRow]
)


class _PortfolioScoped:
    """Base dos repositórios de dado por carteira (ADR 0009).

    Nasce com a carteira já conferida contra a sessão (`api/deps.py`): toda consulta
    filtra pela pessoa **e** pela carteira, e todo insert grava a carteira. Com
    `portfolio_id=None` vale a pessoa inteira, só para ler (exportação LGPD).
    """

    def __init__(self, session: Session, portfolio_id: uuid.UUID | None) -> None:
        self._session = session
        self._portfolio_id = portfolio_id

    @property
    def portfolio_id(self) -> uuid.UUID | None:
        return self._portfolio_id

    def keep_deleted(self, user_id: uuid.UUID, kind: str, rows: Sequence[Base]) -> None:
        """Guarda na lixeira o que vai ser apagado (30 dias)."""
        keep_deleted(self._session, user_id, self._target, kind, rows)

    def _owned(self, table: _ScopedTable, user_id: uuid.UUID) -> ColumnElement[bool]:
        condition = table.user_id == user_id
        if self._portfolio_id is None:
            return condition
        return and_(condition, table.portfolio_id == self._portfolio_id)

    @property
    def _target(self) -> uuid.UUID:
        """A carteira onde gravar; sem carteira (leitura da pessoa inteira) não grava."""
        if self._portfolio_id is None:
            msg = "writing needs a portfolio"
            raise ValueError(msg)
        return self._portfolio_id

    def _saved_keys(
        self,
        table: _KeyedTable,
        user_id: uuid.UUID,
        keys: Iterable[str],
        *,
        excluded: str | None = None,
    ) -> set[str]:
        """Das chaves pedidas, as já gravadas nesta carteira, em lotes; com `excluded`, também
        as das linhas que a pessoa excluiu (importar de novo não as traz)."""
        wanted = list(keys)
        found: set[str] = set()
        for start in range(0, len(wanted), KEY_QUERY_SIZE):
            chunk = wanted[start : start + KEY_QUERY_SIZE]
            found.update(
                self._session.scalars(
                    select(table.dedupe_key).where(
                        self._owned(table, user_id), table.dedupe_key.in_(chunk)
                    )
                )
            )
            if excluded is not None:
                found |= self._excluded(user_id, excluded, chunk)
        return found

    def _excluded(self, user_id: uuid.UUID, kind: str, keys: Sequence[str]) -> set[str]:
        """Chaves de linhas de arquivo que a pessoa excluiu: contam como já existentes."""
        return set(
            self._session.scalars(
                select(ImportExclusionRow.dedupe_key).where(
                    self._owned(ImportExclusionRow, user_id),
                    ImportExclusionRow.kind == kind,
                    ImportExclusionRow.dedupe_key.in_(keys),
                )
            )
        )

    def excluded_keys(self, user_id: uuid.UUID, kind: str, keys: Iterable[str]) -> set[str]:
        """Das linhas do arquivo, as que a pessoa excluiu antes."""
        wanted = list(dict.fromkeys(keys))
        found: set[str] = set()
        for start in range(0, len(wanted), KEY_QUERY_SIZE):
            found |= self._excluded(user_id, kind, wanted[start : start + KEY_QUERY_SIZE])
        return found

    def count_excluded(self, user_id: uuid.UUID, kind: str, keys: Iterable[str]) -> int:
        """Quantas linhas do arquivo a pessoa excluiu antes (o aviso na importação)."""
        return len(self.excluded_keys(user_id, kind, keys))

    def count_exclusions(self, user_id: uuid.UUID) -> int:
        """Linhas de arquivo excluídas pela pessoa (todas as carteiras): têm teto."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(ImportExclusionRow)
                .where(ImportExclusionRow.user_id == user_id)
            )
            or 0
        )

    def include_again(self, user_id: uuid.UUID, kind: str, keys: Iterable[str]) -> set[str]:
        """Esquece as exclusões destas linhas (a pessoa pediu de volta): as que existiam."""
        wanted = list(dict.fromkeys(keys))
        freed: set[str] = set()
        for start in range(0, len(wanted), KEY_QUERY_SIZE):
            freed.update(
                self._session.scalars(
                    delete(ImportExclusionRow)
                    .where(
                        ImportExclusionRow.user_id == user_id,
                        ImportExclusionRow.portfolio_id == self._target,
                        ImportExclusionRow.kind == kind,
                        ImportExclusionRow.dedupe_key.in_(wanted[start : start + KEY_QUERY_SIZE]),
                    )
                    .returning(ImportExclusionRow.dedupe_key)
                )
            )
        return freed

    def exclude_lines(self, user_id: uuid.UUID, kind: str, keys: Iterable[str]) -> None:
        """Põe as linhas na lista de excluídas (também a pedida de volta que não coube)."""
        rows = [
            {
                "user_id": user_id,
                "portfolio_id": self._target,
                "kind": kind,
                "dedupe_key": key,
            }
            for key in keys
        ]
        # 4 parâmetros por linha: o lote fica longe do teto de 65 mil do PostgreSQL.
        for start in range(0, len(rows), EXCLUSION_INSERT_SIZE):
            self._session.execute(
                insert(ImportExclusionRow)
                .values(rows[start : start + EXCLUSION_INSERT_SIZE])
                .on_conflict_do_nothing(index_elements=["portfolio_id", "kind", "dedupe_key"])
            )

    def _exclude(self, user_id: uuid.UUID, kind: str, key: str) -> None:
        self.exclude_lines(user_id, kind, [key])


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


def _any_of(values: Collection[str]) -> ColumnElement[bool]:
    """`= ANY(:array)`: uma lista de qualquer tamanho num parâmetro só."""
    return any_(literal(sorted(values), ARRAY(String)))


def to_trade(row: TradeRow) -> Trade:
    currency = Currency(row.currency)
    return Trade(
        trade_date=row.trade_date,
        ticker=row.ticker,
        side=TradeSide(row.side),
        quantity=row.quantity,
        unit_price=Money(row.unit_price, currency),
        fees=Money(row.fees, currency),
        institution=row.institution,
        accepts_shortfall=row.is_shortfall_accepted,
    )


_LEDGER_ROWS = (TradeRow, CorporateEventRow, IncomeEventRow)
_TWIN_DAYS = 5


class AssetGroupRepository:
    """Códigos agrupados à mão da pessoa (ADR 0029), em todas as carteiras dela."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def mapping(self, user_id: uuid.UUID) -> dict[str, str]:
        rows = self._session.execute(
            select(AssetGroupRow.ticker, AssetGroupRow.parent_ticker).where(
                AssetGroupRow.user_id == user_id
            )
        )
        return {row.ticker: row.parent_ticker for row in rows}

    def save(self, user_id: uuid.UUID, ticker: str, parent: str) -> None:
        self._session.execute(
            insert(AssetGroupRow)
            .values(user_id=user_id, ticker=ticker, parent_ticker=parent)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"],
                set_={"parent_ticker": parent, "updated_at": func.now()},
            )
        )

    def delete(self, user_id: uuid.UUID, ticker: str) -> bool:
        removed = self._session.scalar(
            delete(AssetGroupRow)
            .where(AssetGroupRow.user_id == user_id, AssetGroupRow.ticker == ticker)
            .returning(AssetGroupRow.ticker)
        )
        return removed is not None


class TickerAliasRepository:
    """Trocas de código da pessoa (ADR 0013) e o recálculo das linhas que elas pedem.

    Por pessoa: a troca vale em todas as carteiras dela. Toda negociação, evento e
    provento guarda o código com que entrou (o original): `ticker_before` quando o código
    de hoje é outro. `reapply` recalcula o código de hoje a partir do original seguindo as
    trocas, então registrar, desfazer ou redirecionar uma troca, em qualquer ordem, e
    gravar linhas novas com o código do arquivo dão sempre o mesmo resultado. As chaves de
    deduplicação não mudam. `merge_settings` junta classe, cadastro, teto e metas.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def mapping(self, user_id: uuid.UUID) -> dict[str, str]:
        rows = self._session.execute(
            select(TickerAliasRow.old_ticker, TickerAliasRow.new_ticker).where(
                TickerAliasRow.user_id == user_id
            )
        )
        return {row.old_ticker: row.new_ticker for row in rows}

    def list_rows(self, user_id: uuid.UUID) -> Sequence[TickerAliasRow]:
        return self._session.scalars(
            select(TickerAliasRow)
            .where(TickerAliasRow.user_id == user_id)
            .order_by(TickerAliasRow.old_ticker)
        ).all()

    def save(self, user_id: uuid.UUID, old: str, new: str) -> None:
        self._session.execute(
            insert(TickerAliasRow)
            .values(user_id=user_id, old_ticker=old, new_ticker=new)
            .on_conflict_do_update(
                index_elements=["user_id", "old_ticker"],
                set_={"new_ticker": new, "updated_at": func.now()},
            )
        )

    def delete(self, user_id: uuid.UUID, old: str) -> str | None:
        """Apaga a troca e devolve o código novo que ela tinha (`None` se não existia)."""
        return self._session.scalar(
            delete(TickerAliasRow)
            .where(TickerAliasRow.user_id == user_id, TickerAliasRow.old_ticker == old)
            .returning(TickerAliasRow.new_ticker)
        )

    def _originals(self, user_id: uuid.UUID) -> set[str]:
        """Códigos originais das linhas que hoje estão com outro código."""
        found: set[str] = set()
        for row in _LEDGER_ROWS:
            found.update(
                code
                for code in self._session.scalars(
                    select(row.ticker_before)
                    .where(row.user_id == user_id, row.ticker_before.is_not(None))
                    .distinct()
                )
                if code is not None
            )
        return found

    def reapply(
        self,
        user_id: uuid.UUID,
        mapping: Mapping[str, str],
        codes: Iterable[str] | None = None,
    ) -> int:
        """O código de hoje de cada linha é `resolve(trocas, original)`. Recalcula as
        linhas cujo original está em `codes` (todas as envolvidas em alguma troca, se
        `None`) e devolve quantas mudaram."""
        wanted = set(mapping) | self._originals(user_id) if codes is None else set(codes)
        pairs = [(code, resolve(mapping, code)) for code in sorted(wanted)]
        if not pairs:
            return 0
        renames = values(
            column("orig", String(12)), column("target", String(12)), name="renames"
        ).data(pairs)
        changed = 0
        for row in _LEDGER_ROWS:
            changed += len(
                self._session.scalars(
                    update(row)
                    .where(
                        row.user_id == user_id,
                        func.coalesce(row.ticker_before, row.ticker) == renames.c.orig,
                        row.ticker != renames.c.target,
                    )
                    .values(
                        ticker=renames.c.target,
                        ticker_before=case(
                            (renames.c.target == renames.c.orig, None), else_=renames.c.orig
                        ),
                    )
                    .returning(row.id)
                ).all()
            )
        return changed

    def twin_trades(self, user_id: uuid.UUID, ticker: str, joined: Collection[str]) -> int:
        """Negociações que acabaram de ser juntadas (original em `joined`) e têm uma gêmea
        de outro código do mesmo papel: mesma carteira, lado, quantidade e preço, até 5
        dias de diferença. Talvez a mesma operação lançada por duas fontes antes da troca.
        `EXISTS` para na primeira gêmea de cada linha."""
        row, twin = aliased(TradeRow), aliased(TradeRow)
        original = func.coalesce(row.ticker_before, row.ticker)
        twin_original = func.coalesce(twin.ticker_before, twin.ticker)
        has_twin = (
            exists()
            .where(
                twin.user_id == user_id,
                twin.portfolio_id == row.portfolio_id,
                twin.ticker == ticker,
                twin_original.not_in(list(joined)),
                twin.side == row.side,
                twin.quantity == row.quantity,
                twin.unit_price == row.unit_price,
                func.abs(twin.trade_date - row.trade_date) <= _TWIN_DAYS,
            )
            .correlate(row)
        )
        found = self._session.scalar(
            select(func.count(row.id)).where(
                row.user_id == user_id,
                row.ticker == ticker,
                original.in_(list(joined)),
                has_twin,
            )
        )
        return found or 0

    def merge_settings(self, user_id: uuid.UUID, old: str, new: str) -> None:
        """Classe, cadastro, teto e metas do código antigo vão para o novo. Se o novo já
        tem os seus, valem os dele, e cada campo vazio dele é completado com o do antigo."""
        self._merge_class(user_id, old, new)
        self._merge_profile(user_id, old, new)
        self._merge_asset_settings(user_id, old, new)
        self._merge_asset_goals(user_id, old, new)

    def _merge_class(self, user_id: uuid.UUID, old: str, new: str) -> None:
        twin = aliased(AssetClassRow)
        self._session.execute(
            update(AssetClassRow)
            .where(
                AssetClassRow.user_id == user_id,
                AssetClassRow.ticker == old,
                ~exists()
                .where(twin.user_id == user_id, twin.ticker == new)
                .correlate(AssetClassRow),
            )
            .values(ticker=new)
        )
        self._session.execute(
            delete(AssetClassRow).where(
                AssetClassRow.user_id == user_id, AssetClassRow.ticker == old
            )
        )

    def _merge_profile(self, user_id: uuid.UUID, old: str, new: str) -> None:
        source = aliased(AssetProfileRow)
        fields = (
            "sector",
            "segment",
            "category",
            "manager",
            "administrator",
            "region",
            "notes",
            "annual_fee_pct",
        )
        # CNPJ e razão social andam juntos: os do código novo, ou (sem nenhum) os do antigo.
        mine = AssetProfileRow.cnpj.is_not(None) | AssetProfileRow.legal_name.is_not(None)
        pair = {
            name: case((mine, getattr(AssetProfileRow, name)), else_=getattr(source, name))
            for name in ("cnpj", "legal_name")
        }
        self._session.execute(
            update(AssetProfileRow)
            .where(
                AssetProfileRow.user_id == user_id,
                AssetProfileRow.ticker == new,
                source.user_id == AssetProfileRow.user_id,
                source.ticker == old,
            )
            .values(
                {
                    **{
                        name: func.coalesce(getattr(AssetProfileRow, name), getattr(source, name))
                        for name in fields
                    },
                    **pair,
                }
            )
        )
        twin = aliased(AssetProfileRow)
        self._session.execute(
            update(AssetProfileRow)
            .where(
                AssetProfileRow.user_id == user_id,
                AssetProfileRow.ticker == old,
                ~exists()
                .where(twin.user_id == user_id, twin.ticker == new)
                .correlate(AssetProfileRow),
            )
            .values(ticker=new)
        )
        self._session.execute(
            delete(AssetProfileRow).where(
                AssetProfileRow.user_id == user_id, AssetProfileRow.ticker == old
            )
        )

    def _merge_asset_settings(self, user_id: uuid.UUID, old: str, new: str) -> None:
        """Por carteira: o teto e a meta do novo valem; os que faltam vêm do antigo (o teto
        só na mesma moeda)."""
        source = aliased(AssetSettingsRow)
        keep_target = AssetSettingsRow.target_pct.is_not(None)
        self._session.execute(
            update(AssetSettingsRow)
            .where(
                AssetSettingsRow.user_id == user_id,
                AssetSettingsRow.ticker == new,
                source.user_id == AssetSettingsRow.user_id,
                source.portfolio_id == AssetSettingsRow.portfolio_id,
                source.ticker == old,
            )
            .values(
                ceiling_price=case(
                    (
                        AssetSettingsRow.currency == source.currency,
                        func.coalesce(AssetSettingsRow.ceiling_price, source.ceiling_price),
                    ),
                    else_=AssetSettingsRow.ceiling_price,
                ),
                target_class=case(
                    (keep_target, AssetSettingsRow.target_class), else_=source.target_class
                ),
                target_custom_class_id=case(
                    (keep_target, AssetSettingsRow.target_custom_class_id),
                    else_=source.target_custom_class_id,
                ),
                target_pct=case(
                    (keep_target, AssetSettingsRow.target_pct), else_=source.target_pct
                ),
            )
        )
        twin = aliased(AssetSettingsRow)
        self._session.execute(
            update(AssetSettingsRow)
            .where(
                AssetSettingsRow.user_id == user_id,
                AssetSettingsRow.ticker == old,
                ~exists()
                .where(
                    twin.user_id == user_id,
                    twin.portfolio_id == AssetSettingsRow.portfolio_id,
                    twin.ticker == new,
                )
                .correlate(AssetSettingsRow),
            )
            .values(ticker=new)
        )
        self._session.execute(
            delete(AssetSettingsRow).where(
                AssetSettingsRow.user_id == user_id, AssetSettingsRow.ticker == old
            )
        )

    def _merge_asset_goals(self, user_id: uuid.UUID, old: str, new: str) -> None:
        """Por carteira: se o código novo já tem metas, valem as dele; senão, as do antigo."""
        twin = aliased(AssetGoalRow)
        self._session.execute(
            update(AssetGoalRow)
            .where(
                AssetGoalRow.user_id == user_id,
                AssetGoalRow.ticker == old,
                ~exists()
                .where(
                    twin.user_id == user_id,
                    twin.portfolio_id == AssetGoalRow.portfolio_id,
                    twin.ticker == new,
                )
                .correlate(AssetGoalRow),
            )
            .values(ticker=new)
        )
        self._session.execute(
            delete(AssetGoalRow).where(AssetGoalRow.user_id == user_id, AssetGoalRow.ticker == old)
        )


class AssetProfileRepository:
    """Cadastro dos ativos da pessoa (setor, segmento, gestora, região escolhida)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_rows(self, user_id: uuid.UUID) -> dict[str, AssetProfileRow]:
        rows = self._session.scalars(
            select(AssetProfileRow)
            .where(AssetProfileRow.user_id == user_id)
            .order_by(AssetProfileRow.ticker)
        )
        return {row.ticker: row for row in rows}

    def save(
        self,
        user_id: uuid.UUID,
        ticker: str,
        *,
        sector: str | None,
        segment: str | None,
        manager: str | None,
        administrator: str | None,
        region: str | None,
        cnpj: str | None = None,
        legal_name: str | None = None,
        category: str | None = None,
        keep_category: bool = False,
    ) -> None:
        values = {
            "category": category,
            "sector": sector,
            "segment": segment,
            "manager": manager,
            "administrator": administrator,
            "region": region,
            "cnpj": cnpj,
            "legal_name": legal_name,
        }
        if keep_category:
            del values["category"]
        self._session.execute(
            insert(AssetProfileRow)
            .values(user_id=user_id, ticker=ticker, **values)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"], set_={**values, "updated_at": func.now()}
            )
        )

    def save_notes(self, user_id: uuid.UUID, ticker: str, notes: str | None) -> None:
        """Só a anotação: o resto do cadastro fica como está (e vice-versa no `save`)."""
        self._session.execute(
            insert(AssetProfileRow)
            .values(user_id=user_id, ticker=ticker, notes=notes)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"],
                set_={"notes": notes, "updated_at": func.now()},
            )
        )

    def save_fee(self, user_id: uuid.UUID, ticker: str, annual_fee_pct: Decimal | None) -> None:
        """Só a taxa de administração, como a anotação: o resto do cadastro não muda."""
        self._session.execute(
            insert(AssetProfileRow)
            .values(user_id=user_id, ticker=ticker, annual_fee_pct=annual_fee_pct)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"],
                set_={"annual_fee_pct": annual_fee_pct, "updated_at": func.now()},
            )
        )

    def fill(
        self,
        user_id: uuid.UUID,
        ticker: str,
        *,
        sector: str | None = None,
        segment: str | None = None,
        manager: str | None = None,
        administrator: str | None = None,
        region: str | None = None,
        cnpj: str | None = None,
        legal_name: str | None = None,
    ) -> None:
        """Sugestão (lista fixa, B3, CVM, Yahoo): preenche só o que está vazio, no próprio SQL
        (uma gravação da pessoa ao mesmo tempo nunca é sobrescrita)."""
        values = {
            "sector": sector,
            "segment": segment,
            "manager": manager,
            "administrator": administrator,
            "region": region,
            "cnpj": cnpj,
            "legal_name": legal_name,
        }
        table = AssetProfileRow.__table__
        statement = insert(AssetProfileRow).values(user_id=user_id, ticker=ticker, **values)
        kept = {name: func.coalesce(table.c[name], statement.excluded[name]) for name in values}
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id", "ticker"], set_={**kept, "updated_at": func.now()}
            )
        )

    def delete(self, user_id: uuid.UUID, ticker: str) -> bool:
        """Apaga o cadastro; com anotação, taxa ou categoria (só da pessoa), limpa o resto e
        elas ficam."""
        mine = (
            AssetProfileRow.notes.is_not(None)
            | AssetProfileRow.annual_fee_pct.is_not(None)
            | AssetProfileRow.category.is_not(None)
        )
        where = (AssetProfileRow.user_id == user_id, AssetProfileRow.ticker == ticker)
        removed = self._session.scalars(
            delete(AssetProfileRow).where(*where, ~mine).returning(AssetProfileRow.ticker)
        ).all()
        kept = self._session.scalars(
            update(AssetProfileRow)
            .where(*where, mine)
            .values(
                sector=None,
                segment=None,
                manager=None,
                administrator=None,
                region=None,
                cnpj=None,
                legal_name=None,
                updated_at=func.now(),
            )
            .returning(AssetProfileRow.ticker)
        ).all()
        return bool(removed or kept)


class AssetRepository:
    """Classe escolhida pela pessoa para cada ativo (sem linha = vale a sugestão)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def classes(self, user_id: uuid.UUID) -> dict[str, str]:
        rows = self._session.execute(
            select(AssetClassRow.ticker, AssetClassRow.asset_class).where(
                AssetClassRow.user_id == user_id
            )
        )
        return {row.ticker: row.asset_class for row in rows}

    def set_class(
        self,
        user_id: uuid.UUID,
        ticker: str,
        asset_class: str,
        custom_class_id: uuid.UUID | None = None,
    ) -> None:
        """Grava a classe-base e, se houver, a classe criada pela pessoa (sem ela, limpa)."""
        values = {"asset_class": asset_class, "custom_class_id": custom_class_id}
        statement = (
            insert(AssetClassRow)
            .values(user_id=user_id, ticker=ticker, **values)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"],
                set_={**values, "updated_at": func.now()},
            )
        )
        self._session.execute(statement)

    def assigned_custom(self, user_id: uuid.UUID) -> dict[str, uuid.UUID]:
        """Os ativos que estão numa classe criada pela pessoa."""
        rows = self._session.execute(
            select(AssetClassRow.ticker, AssetClassRow.custom_class_id).where(
                AssetClassRow.user_id == user_id, AssetClassRow.custom_class_id.is_not(None)
            )
        )
        return {row.ticker: row.custom_class_id for row in rows}

    def custom_rows(self, user_id: uuid.UUID) -> Sequence[CustomClassRow]:
        return self._session.scalars(
            select(CustomClassRow)
            .where(CustomClassRow.user_id == user_id)
            .order_by(CustomClassRow.currency, CustomClassRow.name, CustomClassRow.id)
        ).all()

    def add_custom(
        self, user_id: uuid.UUID, *, name: str, currency: str, base_class: str
    ) -> CustomClassRow:
        row = CustomClassRow(user_id=user_id, name=name, currency=currency, base_class=base_class)
        self._session.add(row)
        self._session.flush()
        return row

    def rename_custom(self, user_id: uuid.UUID, class_id: uuid.UUID, name: str) -> None:
        self._session.execute(
            update(CustomClassRow)
            .where(CustomClassRow.user_id == user_id, CustomClassRow.id == class_id)
            .values(name=name, updated_at=func.now())
        )

    def delete_custom(self, user_id: uuid.UUID, class_id: uuid.UUID) -> None:
        """Apaga a classe criada, em todas as carteiras da pessoa. Ativos e investimentos
        ficam na classe-base (o banco limpa a ligação); a meta da classe soma na da base,
        para cada carteira continuar em 100%; as metas por ativo dela saem."""
        moved = (
            select(
                CustomClassTargetRow.user_id,
                CustomClassTargetRow.portfolio_id,
                CustomClassRow.currency,
                CustomClassRow.base_class,
                CustomClassTargetRow.target_pct,
            )
            .join(CustomClassRow, CustomClassRow.id == CustomClassTargetRow.custom_class_id)
            .where(
                CustomClassTargetRow.user_id == user_id,
                CustomClassRow.user_id == user_id,
                CustomClassRow.id == class_id,
            )
        )
        merged = insert(AllocationTargetRow).from_select(
            ["user_id", "portfolio_id", "currency", "asset_class", "target_pct"], moved
        )
        self._session.execute(
            merged.on_conflict_do_update(
                index_elements=["portfolio_id", "currency", "asset_class"],
                set_={
                    "target_pct": AllocationTargetRow.target_pct + merged.excluded.target_pct,
                    "updated_at": func.now(),
                },
            )
        )
        of_class = (
            AssetSettingsRow.user_id == user_id,
            AssetSettingsRow.target_custom_class_id == class_id,
        )
        self._session.execute(
            delete(AssetSettingsRow).where(*of_class, AssetSettingsRow.ceiling_price.is_(None))
        )
        self._session.execute(
            update(AssetSettingsRow)
            .where(*of_class)
            .values(
                target_class=None,
                target_custom_class_id=None,
                target_pct=None,
                updated_at=func.now(),
            )
        )
        self._session.execute(
            delete(CustomClassRow).where(
                CustomClassRow.user_id == user_id, CustomClassRow.id == class_id
            )
        )

    def clear_class(self, user_id: uuid.UUID, ticker: str) -> None:
        self._session.execute(
            delete(AssetClassRow).where(
                AssetClassRow.user_id == user_id, AssetClassRow.ticker == ticker
            )
        )


class AssetSettingsRepository(_PortfolioScoped):
    """Preço teto e meta na classe de cada ativo (uma linha por usuário e ativo)."""

    def list_rows(self, user_id: uuid.UUID) -> Sequence[AssetSettingsRow]:
        return self._session.scalars(
            select(AssetSettingsRow)
            .where(self._owned(AssetSettingsRow, user_id))
            .order_by(AssetSettingsRow.ticker)
        ).all()

    def set_ceiling(
        self, user_id: uuid.UUID, ticker: str, currency: str, ceiling_price: Decimal
    ) -> None:
        statement = (
            insert(AssetSettingsRow)
            .values(
                user_id=user_id,
                portfolio_id=self._target,
                ticker=ticker,
                currency=currency,
                ceiling_price=ceiling_price,
            )
            .on_conflict_do_update(
                index_elements=["portfolio_id", "ticker"],
                set_={
                    "ceiling_price": ceiling_price,
                    "currency": currency,
                    "updated_at": func.now(),
                },
            )
        )
        self._session.execute(statement)

    def clear_ceiling(self, user_id: uuid.UUID, ticker: str) -> bool:
        """Tira o teto; devolve se havia um. Linha sem meta sai inteira."""
        mine = (self._owned(AssetSettingsRow, user_id), AssetSettingsRow.ticker == ticker)
        had = self._session.scalar(
            select(AssetSettingsRow.ticker).where(
                *mine, AssetSettingsRow.ceiling_price.is_not(None)
            )
        )
        self._session.execute(
            delete(AssetSettingsRow).where(*mine, AssetSettingsRow.target_pct.is_(None))
        )
        self._session.execute(
            update(AssetSettingsRow)
            .where(*mine, AssetSettingsRow.ceiling_price.is_not(None))
            .values(ceiling_price=None, updated_at=func.now())
        )
        return had is not None

    def replace_targets(
        self,
        user_id: uuid.UUID,
        *,
        currency: str,
        asset_class: str,
        targets: Mapping[str, Decimal],
        custom_class_id: uuid.UUID | None = None,
    ) -> None:
        """Troca as metas por ativo de uma classe (dentro da transação da requisição). A
        classe-base e as criadas a partir dela não se misturam."""
        of_class = (
            self._owned(AssetSettingsRow, user_id),
            AssetSettingsRow.currency == currency,
            AssetSettingsRow.target_class == asset_class,
            AssetSettingsRow.target_custom_class_id.is_not_distinct_from(custom_class_id),
        )
        self._session.execute(
            delete(AssetSettingsRow).where(*of_class, AssetSettingsRow.ceiling_price.is_(None))
        )
        self._session.execute(
            update(AssetSettingsRow)
            .where(*of_class)
            .values(
                target_class=None,
                target_custom_class_id=None,
                target_pct=None,
                updated_at=func.now(),
            )
        )
        for ticker, target in targets.items():
            statement = (
                insert(AssetSettingsRow)
                .values(
                    user_id=user_id,
                    portfolio_id=self._target,
                    ticker=ticker,
                    currency=currency,
                    target_class=asset_class,
                    target_custom_class_id=custom_class_id,
                    target_pct=target,
                )
                .on_conflict_do_update(
                    index_elements=["portfolio_id", "ticker"],
                    set_={
                        "currency": currency,
                        "target_class": asset_class,
                        "target_custom_class_id": custom_class_id,
                        "target_pct": target,
                        "updated_at": func.now(),
                    },
                )
            )
            self._session.execute(statement)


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


class WatchlistRepository:
    """Ativos acompanhados pela pessoa (uma linha por usuário e ativo)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_rows(self, user_id: uuid.UUID) -> Sequence[WatchlistItemRow]:
        return self._session.scalars(
            select(WatchlistItemRow)
            .where(WatchlistItemRow.user_id == user_id)
            .order_by(WatchlistItemRow.ticker)
        ).all()

    def count(self, user_id: uuid.UUID) -> int:
        return int(
            self._session.scalar(
                select(func.count())
                .select_from(WatchlistItemRow)
                .where(WatchlistItemRow.user_id == user_id)
            )
            or 0
        )

    def exists(self, user_id: uuid.UUID, ticker: str) -> bool:
        found = self._session.scalar(
            select(WatchlistItemRow.ticker).where(
                WatchlistItemRow.user_id == user_id, WatchlistItemRow.ticker == ticker
            )
        )
        return found is not None

    def save(
        self,
        user_id: uuid.UUID,
        ticker: str,
        *,
        currency: str,
        ceiling_price: Decimal | None,
        max_price_to_book: Decimal | None,
        note: str | None,
    ) -> None:
        values = {
            "currency": currency,
            "ceiling_price": ceiling_price,
            "max_price_to_book": max_price_to_book,
            "note": note,
        }
        self._session.execute(
            insert(WatchlistItemRow)
            .values(user_id=user_id, ticker=ticker, **values)
            .on_conflict_do_update(
                index_elements=["user_id", "ticker"], set_={**values, "updated_at": func.now()}
            )
        )

    def delete(self, user_id: uuid.UUID, ticker: str) -> bool:
        removed = self._session.scalars(
            delete(WatchlistItemRow)
            .where(WatchlistItemRow.user_id == user_id, WatchlistItemRow.ticker == ticker)
            .returning(WatchlistItemRow.ticker)
        ).all()
        return bool(removed)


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


class AuditRepository:
    """Registro do que mudou na conta (ação + resumo curto, sem valores)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def record(self, user_id: uuid.UUID, action: str, detail: str) -> None:
        self._session.add(AuditEventRow(user_id=user_id, action=action, detail=detail[:200]))

    def count_since(
        self, user_id: uuid.UUID, action: str, since: datetime, *, detail: str | None = None
    ) -> int:
        """Quantas vezes a ação aconteceu desde `since` (índice user_id + created_at);
        com `detail`, só as com exatamente esse resumo."""
        wanted = [] if detail is None else [AuditEventRow.detail == detail[:200]]
        return (
            self._session.scalar(
                select(func.count())
                .select_from(AuditEventRow)
                .where(
                    AuditEventRow.user_id == user_id,
                    AuditEventRow.created_at >= since,
                    AuditEventRow.action == action,
                    *wanted,
                )
            )
            or 0
        )

    def recent(self, user_id: uuid.UUID, limit: int = 50) -> Sequence[AuditEventRow]:
        """Os `limit` mais recentes primeiro (tela de atividade)."""
        return self._session.scalars(
            select(AuditEventRow)
            .where(AuditEventRow.user_id == user_id)
            .order_by(AuditEventRow.created_at.desc(), AuditEventRow.id)
            .limit(limit)
        ).all()

    def iter_all(self, user_id: uuid.UUID, page_size: int = 1000) -> Iterator[AuditEventRow]:
        """Todos os eventos da pessoa, mais recentes primeiro, em páginas de `page_size`
        (keyset por `created_at`, `id`, pelo índice `user_id` + `created_at`): a
        exportação nunca pede a tabela inteira numa consulta só."""
        last: tuple[datetime, uuid.UUID] | None = None
        while True:
            query = select(AuditEventRow).where(AuditEventRow.user_id == user_id)
            if last is not None:
                query = query.where(
                    or_(
                        AuditEventRow.created_at < last[0],
                        and_(AuditEventRow.created_at == last[0], AuditEventRow.id > last[1]),
                    )
                )
            page = self._session.scalars(
                query.order_by(AuditEventRow.created_at.desc(), AuditEventRow.id).limit(page_size)
            ).all()
            yield from page
            if len(page) < page_size:
                return
            last = (page[-1].created_at, page[-1].id)

    def remove_older_than(self, cutoff: datetime) -> int:
        """Retenção (D3): apaga os eventos de antes de `cutoff`, de todas as pessoas."""
        gone = self._session.execute(delete(AuditEventRow).where(AuditEventRow.created_at < cutoff))
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult


class CorporateEventRepository(_PortfolioScoped):
    """Desdobros, grupamentos, bonificações e subscrições de um usuário."""

    def list_rows(
        self, user_id: uuid.UUID, *, ticker: str | None = None
    ) -> Sequence[CorporateEventRow]:
        query = (
            select(CorporateEventRow)
            .where(self._owned(CorporateEventRow, user_id))
            .order_by(CorporateEventRow.event_date.desc(), CorporateEventRow.created_at.desc())
        )
        if ticker is not None:
            query = query.where(CorporateEventRow.ticker == ticker)
        return self._session.scalars(query).all()

    def count(self, user_id: uuid.UUID) -> int:
        """Para o teto (`application/limits.py`): conta a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(CorporateEventRow)
                .where(CorporateEventRow.user_id == user_id)
            )
            or 0
        )

    def existing_keys(self, user_id: uuid.UUID, keys: Iterable[str]) -> set[str]:
        """Chaves já gravadas ou que a pessoa excluiu: importar de novo não as traz."""
        return self._saved_keys(CorporateEventRow, user_id, keys, excluded="event")

    def exclude_event(self, user_id: uuid.UUID, row: CorporateEventRow) -> None:
        """Exclui um evento do arquivo e lembra a chave: importar de novo não o traz."""
        self._exclude(user_id, "event", row.dedupe_key)
        self.delete(user_id, row.id)

    def add_events(
        self,
        user_id: uuid.UUID,
        import_id: uuid.UUID | None,
        events: Sequence[tuple[CorporateEvent, str]],
    ) -> list[uuid.UUID]:
        """Insere ignorando chaves já existentes (idempotente). Devolve os ids novos."""
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "import_id": import_id,
                "event_date": event.event_date,
                "ticker": event.ticker,
                "kind": event.kind.value,
                "quantity": event.quantity,
                "unit_cost": None if event.unit_cost is None else event.unit_cost.amount,
                "currency": event.currency.value,
                "dedupe_key": key,
            }
            for event, key in events
        ]
        inserted: list[uuid.UUID] = []
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = (
                insert(CorporateEventRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
                .returning(CorporateEventRow.id)
            )
            inserted.extend(self._session.scalars(statement).all())
        return inserted

    def get(self, user_id: uuid.UUID, event_id: uuid.UUID) -> CorporateEventRow | None:
        return self._session.scalar(
            select(CorporateEventRow).where(
                self._owned(CorporateEventRow, user_id), CorporateEventRow.id == event_id
            )
        )

    def edit(
        self, row: CorporateEventRow, event: CorporateEvent, *, ticker: str, key: str | None
    ) -> None:
        """Corrige o evento no lugar (mesmo id e mesma importação). `ticker` é o código
        original da linha (troca de código: `reapply_aliases` depois). Chave `None` = a do
        arquivo fica, então reimportar acha a linha e não traz a versão do arquivo de volta;
        no manual vem a chave dos campos novos."""
        row.event_date = event.event_date
        row.ticker = ticker
        row.ticker_before = None
        row.kind = event.kind.value
        row.quantity = event.quantity
        row.currency = event.currency.value
        row.unit_cost = None if event.unit_cost is None else event.unit_cost.amount
        if key is not None:
            row.dedupe_key = key

    @staticmethod
    def confirm(row: CorporateEventRow, import_id: uuid.UUID) -> None:
        """O extrato trouxe um evento que a pessoa lançou: a linha passa a ser do arquivo, e
        excluir, editar e importar de novo valem como nas outras dele. `typed_quantity`
        guarda o que ela lançou (ver `give_back`)."""
        row.typed_quantity = row.quantity
        row.import_id = import_id

    def confirmed_by(self, user_id: uuid.UUID, import_id: uuid.UUID) -> Sequence[CorporateEventRow]:
        """Eventos lançados à mão que esta importação confirmou."""
        return self._session.scalars(
            select(CorporateEventRow).where(
                self._owned(CorporateEventRow, user_id),
                CorporateEventRow.import_id == import_id,
                CorporateEventRow.typed_quantity.is_not(None),
            )
        ).all()

    def give_back(
        self, row: CorporateEventRow, event: CorporateEvent, *, ticker: str, key: str
    ) -> None:
        """Desfeita a importação, o evento volta a ser só da pessoa."""
        row.import_id = None
        row.typed_quantity = None
        self.edit(row, event, ticker=ticker, key=key)

    def delete(self, user_id: uuid.UUID, event_id: uuid.UUID) -> None:
        self._session.execute(
            delete(CorporateEventRow).where(
                self._owned(CorporateEventRow, user_id), CorporateEventRow.id == event_id
            )
        )


class SubscriptionRightsRepository(_PortfolioScoped):
    """Movimentos de direitos e recibos de subscrição (ADR 0030), fora do ledger."""

    def list_moves(self, user_id: uuid.UUID) -> list[RightsMove]:
        return [to_rights_move(row) for row in self.list_rows(user_id)]

    def list_rows(self, user_id: uuid.UUID) -> Sequence[SubscriptionRightRow]:
        return self._session.scalars(
            select(SubscriptionRightRow)
            .where(self._owned(SubscriptionRightRow, user_id))
            .order_by(
                SubscriptionRightRow.move_date,
                SubscriptionRightRow.created_at,
                SubscriptionRightRow.id,
            )
        ).all()

    def count(self, user_id: uuid.UUID) -> int:
        """Para o teto (`application/limits.py`): conta a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(SubscriptionRightRow)
                .where(SubscriptionRightRow.user_id == user_id)
            )
            or 0
        )

    def existing_keys(self, user_id: uuid.UUID, keys: Sequence[str]) -> set[str]:
        """Das chaves pedidas, as que já estão nesta carteira (em lotes)."""
        return self._saved_keys(SubscriptionRightRow, user_id, keys)

    def add(
        self, user_id: uuid.UUID, import_id: uuid.UUID, moves: Sequence[tuple[RightsMove, str]]
    ) -> int:
        """(movimento, chave); ignora chaves que já existem nesta carteira. Devolve os novos."""
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "import_id": import_id,
                "move_date": move.day,
                "ticker": move.ticker,
                "kind": move.kind.value,
                "quantity": move.quantity,
                "unit_price": None if move.unit_price is None else move.unit_price.amount,
                "dedupe_key": key,
            }
            for move, key in moves
        ]
        inserted = 0
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = (
                insert(SubscriptionRightRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
                .returning(SubscriptionRightRow.id)
            )
            inserted += len(self._session.scalars(statement).all())
        return inserted


def to_rights_move(row: SubscriptionRightRow) -> RightsMove:
    return RightsMove(
        day=row.move_date,
        ticker=row.ticker,
        kind=RightsMoveKind(row.kind),
        quantity=row.quantity,
        unit_price=None if row.unit_price is None else Money(row.unit_price, Currency.BRL),
    )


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


class IndexRateRepository:
    """Taxas diárias de índices públicos (referência global, sem `user_id`)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def rates(self, series: str, start: date, end: date) -> dict[date, Decimal]:
        rows = self._session.execute(
            select(IndexRateRow.rate_date, IndexRateRow.rate).where(
                IndexRateRow.series == series,
                IndexRateRow.rate_date >= start,
                IndexRateRow.rate_date <= end,
            )
        ).all()
        return {row.rate_date: row.rate for row in rows}

    def save(self, series: str, rates: Mapping[date, Decimal]) -> None:
        """Guarda dias novos; dias já guardados não mudam (dado publicado é fechado)."""
        rows = [{"series": series, "rate_date": day, "rate": rate} for day, rate in rates.items()]
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            self._session.execute(
                insert(IndexRateRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["series", "rate_date"])
            )


class PriceHistoryRepository:
    """Fechamentos públicos por ativo e dia e o intervalo já pedido de cada ativo
    (referência global, sem `user_id`).

    Com `writer`, cada `save` grava numa transação própria e curta (DE-4): o cache é de
    todos, então não fica preso à transação de quem pediu (que segurava o `ON CONFLICT`
    de outra pessoa até o fim do pedido e jogava fora o que veio do provedor se o pedido
    desse erro depois). Falha ao gravar vira aviso: é só cache, e o intervalo não marcado
    é pedido de novo na próxima visita."""

    def __init__(self, session: Session, writer: sessionmaker[Session] | None = None) -> None:
        self._session = session
        self._writer = writer

    def coverages(
        self, keys: Iterable[tuple[str, Currency]]
    ) -> dict[tuple[str, Currency], tuple[date, date]]:
        wanted = sorted({(ticker, currency.value) for ticker, currency in keys})
        if not wanted:
            return {}
        rows = self._session.execute(
            select(
                PriceCoverageRow.ticker,
                PriceCoverageRow.currency,
                PriceCoverageRow.covered_from,
                PriceCoverageRow.covered_until,
            ).where(tuple_(PriceCoverageRow.ticker, PriceCoverageRow.currency).in_(wanted))
        )
        return {
            (row.ticker, Currency(row.currency)): (row.covered_from, row.covered_until)
            for row in rows
        }

    def closes_between(
        self, keys: Iterable[tuple[str, Currency]], start: date, end: date
    ) -> dict[str, dict[date, Decimal]]:
        """Fechamentos de um intervalo (a parte diária da série: todos os dias contam)."""
        wanted = sorted({(ticker, currency.value) for ticker, currency in keys})
        result: dict[str, dict[date, Decimal]] = {ticker: {} for ticker, _ in wanted}
        if not wanted or start > end:
            return result
        rows = self._session.execute(
            select(PriceHistoryRow.ticker, PriceHistoryRow.price_date, PriceHistoryRow.close).where(
                tuple_(PriceHistoryRow.ticker, PriceHistoryRow.currency).in_(wanted),
                PriceHistoryRow.price_date.between(start, end),
            )
        )
        for row in rows:
            result[row.ticker][row.price_date] = row.close
        return result

    def last_closes_at(
        self, keys: Iterable[tuple[str, Currency]], points: Iterable[date], max_stale_days: int
    ) -> dict[str, dict[date, Decimal]]:
        """O último fechamento até cada ponto (de no máximo `max_stale_days` antes), por
        ativo: no máximo uma linha por ponto e ativo, nunca o histórico inteiro (a parte
        semanal da série). `JOIN LATERAL` com `LIMIT 1` pela chave primária."""
        wanted = sorted({(ticker, currency.value) for ticker, currency in keys})
        result: dict[str, dict[date, Decimal]] = {ticker: {} for ticker, _ in wanted}
        days = sorted(set(points))
        if not wanted or not days:
            return result
        rows = self._session.execute(
            text(
                """
                SELECT
                    k.ticker,
                    found.price_date,
                    found.close
                FROM unnest(CAST(:tickers AS VARCHAR[]), CAST(:currencies AS VARCHAR[]))
                    AS k(ticker, currency)
                CROSS JOIN unnest(CAST(:points AS DATE[])) AS p(point)
                JOIN LATERAL (
                    SELECT h.price_date, h.close
                    FROM price_history AS h
                    WHERE h.ticker = k.ticker
                        AND h.currency = k.currency
                        AND h.price_date <= p.point
                        AND h.price_date >= p.point - CAST(:stale AS INTEGER)
                    ORDER BY h.price_date DESC
                    LIMIT 1
                ) AS found ON TRUE
                """
            ),
            {
                "tickers": [ticker for ticker, _ in wanted],
                "currencies": [currency for _, currency in wanted],
                "points": days,
                "stale": max_stale_days,
            },
        )
        for row in rows:
            result[row.ticker][row.price_date] = row.close
        return result

    def last_close_before(
        self, asked: Iterable[tuple[str, Currency, date]], max_stale_days: int
    ) -> dict[str, dict[date, Decimal]]:
        """O último fechamento até cada dia pedido (de no máximo `max_stale_days` antes), na
        chave do dia pedido: uma linha por par (ativo, dia), pela chave primária."""
        wanted = sorted({(ticker, currency.value, day) for ticker, currency, day in asked})
        result: dict[str, dict[date, Decimal]] = {}
        if not wanted:
            return result
        rows = self._session.execute(
            text(
                """
                SELECT
                    k.ticker,
                    k.day,
                    found.close
                FROM unnest(
                    CAST(:tickers AS VARCHAR[]),
                    CAST(:currencies AS VARCHAR[]),
                    CAST(:days AS DATE[])
                ) AS k(ticker, currency, day)
                JOIN LATERAL (
                    SELECT h.close
                    FROM price_history AS h
                    WHERE h.ticker = k.ticker
                        AND h.currency = k.currency
                        AND h.price_date <= k.day
                        AND h.price_date >= k.day - CAST(:stale AS INTEGER)
                    ORDER BY h.price_date DESC
                    LIMIT 1
                ) AS found ON TRUE
                """
            ),
            {
                "tickers": [ticker for ticker, _, _ in wanted],
                "currencies": [currency for _, currency, _ in wanted],
                "days": [day for _, _, day in wanted],
                "stale": max_stale_days,
            },
        )
        for row in rows:
            result.setdefault(row.ticker, {})[row.day] = row.close
        return result

    def save(
        self,
        ticker: str,
        currency: Currency,
        closes: Mapping[date, Decimal],
        covered: tuple[date, date] | None,
    ) -> None:
        """Guarda dias novos (os já guardados não mudam) e, com `covered`, estende o
        intervalo pedido."""
        if self._writer is None:
            _save_closes(self._session, ticker, currency, closes, covered)
            return
        try:
            with transaction(self._writer) as own:
                _save_closes(own, ticker, currency, closes, covered)
        except SQLAlchemyError as exc:
            logger.warning("price cache write skipped: %s", type(exc).__name__)


def _save_closes(
    session: Session,
    ticker: str,
    currency: Currency,
    closes: Mapping[date, Decimal],
    covered: tuple[date, date] | None,
) -> None:
    rows = [
        {"ticker": ticker, "currency": currency.value, "price_date": day, "close": close}
        for day, close in sorted(closes.items())
    ]
    for start in range(0, len(rows), INSERT_BATCH_SIZE):
        session.execute(
            insert(PriceHistoryRow)
            .values(rows[start : start + INSERT_BATCH_SIZE])
            .on_conflict_do_nothing(index_elements=["ticker", "currency", "price_date"])
        )
    if covered is None:
        return
    statement = insert(PriceCoverageRow).values(
        ticker=ticker,
        currency=currency.value,
        covered_from=covered[0],
        covered_until=covered[1],
    )
    table = PriceCoverageRow.__table__.c
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["ticker", "currency"],
            set_={
                "covered_from": func.least(table.covered_from, statement.excluded.covered_from),
                "covered_until": func.greatest(
                    table.covered_until, statement.excluded.covered_until
                ),
                "updated_at": func.now(),
            },
        )
    )


def to_corporate_event(row: CorporateEventRow) -> CorporateEvent:
    currency = Currency(row.currency)
    return CorporateEvent(
        event_date=row.event_date,
        ticker=row.ticker,
        kind=CorporateEventKind(row.kind),
        quantity=row.quantity,
        currency=currency,
        unit_cost=None if row.unit_cost is None else Money(row.unit_cost, currency),
    )


def to_holding_entry(row: HoldingEntryRow, currency: Currency) -> HoldingEntry:
    return HoldingEntry(
        entry_date=row.entry_date,
        kind=HoldingEntryKind(row.kind),
        amount=Money(row.amount, currency),
    )


def kept_gross(row: IncomeEventRow, event: IncomeEvent, *, typed: bool) -> Decimal | None:
    """Bruto da correção. `typed` (o formulário): o que veio, e sem o retido não há bruto.
    Planilha e conferência do Yahoo não trazem o bruto: guardam o **retido** de antes
    (bruto menos recebido) sobre o novo recebido, para mudar o valor não mudar o imposto retido."""
    if event.gross is not None:
        return event.gross.amount
    kept = row.gross_amount
    if typed or kept is None or row.currency != event.amount.currency.value:
        return None
    gross = event.amount.amount + (kept - row.amount)
    return gross if gross < MAX_STORED_MONEY else None


def to_income_event(row: IncomeEventRow) -> IncomeEvent:
    currency = Currency(row.currency)
    return IncomeEvent(
        pay_date=row.pay_date,
        ticker=row.ticker,
        kind=IncomeKind(row.kind),
        amount=Money(row.amount, currency),
        ex_date=row.ex_date,
        quantity=row.quantity,
        per_share=row.per_share,
        reimbursement=row.reimbursement,
    )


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


class TaxRepository:
    """Dados fiscais que só a pessoa informa: prejuízo a compensar de antes do ledger, por
    grupo, e DARFs pagos (sempre do usuário da sessão)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def opening_losses(self, user_id: uuid.UUID) -> dict[str, Decimal]:
        rows = self._session.execute(
            select(TaxOpeningLossRow.pool, TaxOpeningLossRow.amount).where(
                TaxOpeningLossRow.user_id == user_id
            )
        ).all()
        return dict(rows)

    def set_opening_losses(self, user_id: uuid.UUID, losses: Mapping[str, Decimal]) -> None:
        """Grava cada grupo (zero apaga a linha): um upsert por grupo."""
        for pool, amount in sorted(losses.items()):
            if amount == 0:
                self._session.execute(
                    delete(TaxOpeningLossRow).where(
                        TaxOpeningLossRow.user_id == user_id, TaxOpeningLossRow.pool == pool
                    )
                )
                continue
            statement = insert(TaxOpeningLossRow).values(user_id=user_id, pool=pool, amount=amount)
            self._session.execute(
                statement.on_conflict_do_update(
                    index_elements=["user_id", "pool"],
                    set_={"amount": statement.excluded.amount, "updated_at": func.now()},
                )
            )

    def list_rows(self, user_id: uuid.UUID) -> Sequence[TaxOpeningLossRow]:
        """Linhas como estão gravadas, para a exportação."""
        return self._session.scalars(
            select(TaxOpeningLossRow)
            .where(TaxOpeningLossRow.user_id == user_id)
            .order_by(TaxOpeningLossRow.pool)
        ).all()

    def payments(self, user_id: uuid.UUID) -> dict[date, DarfPaymentRow]:
        """Pagamentos de DARF da pessoa, pelo primeiro dia do mês de apuração."""
        rows = self._session.scalars(
            select(DarfPaymentRow)
            .where(DarfPaymentRow.user_id == user_id)
            .order_by(DarfPaymentRow.period)
        ).all()
        return {row.period: row for row in rows}

    def save_payment(
        self,
        user_id: uuid.UUID,
        period: date,
        *,
        paid_on: date,
        principal: Decimal,
        fine: Decimal,
        interest: Decimal,
    ) -> None:
        """Grava ou troca o pagamento do mês (upsert por pessoa e mês)."""
        values = {"paid_on": paid_on, "principal": principal, "fine": fine, "interest": interest}
        statement = insert(DarfPaymentRow).values(user_id=user_id, period=period, **values)
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id", "period"],
                set_={**values, "updated_at": func.now()},
            )
        )

    def delete_payment(self, user_id: uuid.UUID, period: date) -> bool:
        result = self._session.execute(
            delete(DarfPaymentRow).where(
                DarfPaymentRow.user_id == user_id, DarfPaymentRow.period == period
            )
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult


class TwoFactorRepository:
    """Verificação em duas etapas: segredo cifrado, códigos de recuperação (hash) e o
    desafio da segunda etapa do login. Sempre por `user_id` ou pelo hash do desafio."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: uuid.UUID) -> UserTotpRow | None:
        return self._session.get(UserTotpRow, user_id)

    def save_pending(self, user_id: uuid.UUID, secret: bytes) -> None:
        """Novo segredo ainda não ligado (troca o pendente; nunca o ligado)."""
        statement = insert(UserTotpRow).values(user_id=user_id, secret=secret)
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    "secret": statement.excluded.secret,
                    "last_step": None,
                    "updated_at": func.now(),
                },
                where=UserTotpRow.enabled_at.is_(None),
            )
        )

    def enable(self, user_id: uuid.UUID, at: datetime, step: int, *, secret: bytes) -> bool:
        """Liga só se ainda estiver pendente e com o mesmo segredo conferido (atômico)."""
        result = self._session.execute(
            update(UserTotpRow)
            .where(
                UserTotpRow.user_id == user_id,
                UserTotpRow.enabled_at.is_(None),
                UserTotpRow.secret == secret,
            )
            .values(enabled_at=at, last_step=step)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def lock_user(self, user_id: uuid.UUID) -> None:
        """Serializa a segunda etapa da mesma pessoa até o fim da transação.

        Chave própria (hash de "2fa:" + id), separada do lock do ledger: um login não
        espera uma importação.
        """
        self._session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(f"2fa:{user_id}", 0)))
        )

    def use_step(self, user_id: uuid.UUID, step: int) -> bool:
        """Grava o passo aceito se for posterior ao último (atômico: sem reuso em corrida)."""
        result = self._session.execute(
            update(UserTotpRow)
            .where(
                UserTotpRow.user_id == user_id,
                (UserTotpRow.last_step.is_(None)) | (UserTotpRow.last_step < step),
            )
            .values(last_step=step)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def remove(self, user_id: uuid.UUID) -> None:
        self._session.execute(delete(UserTotpRow).where(UserTotpRow.user_id == user_id))
        self._session.execute(delete(RecoveryCodeRow).where(RecoveryCodeRow.user_id == user_id))

    def replace_recovery_codes(self, user_id: uuid.UUID, hashes: Sequence[str]) -> None:
        self._session.execute(delete(RecoveryCodeRow).where(RecoveryCodeRow.user_id == user_id))
        self._session.add_all(RecoveryCodeRow(user_id=user_id, code_hash=h) for h in hashes)

    def use_recovery_code(self, user_id: uuid.UUID, code_hash: str, now: datetime) -> bool:
        """Marca o código como usado se ele existe e ainda não foi usado (atômico)."""
        result = self._session.execute(
            update(RecoveryCodeRow)
            .where(
                RecoveryCodeRow.user_id == user_id,
                RecoveryCodeRow.code_hash == code_hash,
                RecoveryCodeRow.used_at.is_(None),
            )
            .values(used_at=now)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def unused_recovery_codes(self, user_id: uuid.UUID) -> int:
        return (
            self._session.scalar(
                select(func.count())
                .select_from(RecoveryCodeRow)
                .where(RecoveryCodeRow.user_id == user_id, RecoveryCodeRow.used_at.is_(None))
            )
            or 0
        )

    def add_challenge(self, token_hash: str, user_id: uuid.UUID, expires_at: datetime) -> None:
        self._session.add(
            LoginChallengeRow(token_hash=token_hash, user_id=user_id, expires_at=expires_at)
        )

    def reserve_attempt(
        self, token_hash: str, now: datetime, max_attempts: int
    ) -> tuple[uuid.UUID, int] | None:
        """Gasta uma tentativa **antes** de conferir o código, num só comando.

        Devolve (pessoa, tentativas já gastas) ou `None` se o desafio venceu, não existe
        ou já usou todas: pedidos em paralelo nunca passam de `max_attempts`.
        """
        row = self._session.execute(
            update(LoginChallengeRow)
            .where(
                LoginChallengeRow.token_hash == token_hash,
                LoginChallengeRow.expires_at > now,
                LoginChallengeRow.attempts < max_attempts,
            )
            .values(attempts=LoginChallengeRow.attempts + 1)
            .returning(LoginChallengeRow.user_id, LoginChallengeRow.attempts)
        ).one_or_none()
        return (row.user_id, row.attempts) if row else None

    def remove_challenge(self, token_hash: str) -> None:
        self._session.execute(
            delete(LoginChallengeRow).where(LoginChallengeRow.token_hash == token_hash)
        )

    def remove_challenges_for(self, user_id: uuid.UUID) -> None:
        """Derruba os desafios pendentes da pessoa (troca ou redefinição de senha): quem
        acertou a senha antiga não termina o login com o código."""
        self._session.execute(delete(LoginChallengeRow).where(LoginChallengeRow.user_id == user_id))

    def remove_expired_challenges(self, now: datetime) -> int:
        gone = self._session.execute(
            delete(LoginChallengeRow).where(LoginChallengeRow.expires_at <= now)
        )
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult
