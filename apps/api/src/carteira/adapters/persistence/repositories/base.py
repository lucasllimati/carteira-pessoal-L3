"""O que os repositórios dividem: filtro por pessoa e carteira, tamanhos de lote e conversões."""

import uuid
from collections.abc import Collection, Iterable, Sequence
from decimal import Decimal

from sqlalchemy import (
    ColumnElement,
    String,
    and_,
    any_,
    delete,
    func,
    literal,
    select,
)
from sqlalchemy.dialects.postgresql import ARRAY, insert
from sqlalchemy.orm import Session

from carteira.adapters.persistence.db import Base
from carteira.adapters.persistence.models import (
    AllocationTargetRow,
    AssetGoalRow,
    AssetSettingsRow,
    BrokerageNoteFeeRow,
    BrokerageNoteRow,
    ContributionPlanRow,
    CorporateEventRow,
    CustomClassTargetRow,
    DollarConversionRow,
    HoldingEntryRow,
    HoldingRow,
    ImportExclusionRow,
    ImportRow,
    IncomeAnnouncementRow,
    IncomeAutoDismissalRow,
    IncomeEventRow,
    IssueConfirmationRow,
    LendingSettlementRow,
    LoanExitRow,
    SubscriptionRightRow,
    TradeRow,
)
from carteira.adapters.persistence.trash import keep_deleted
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    Trade,
    TradeSide,
)
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.rights import RightsMove, RightsMoveKind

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
    | type[DollarConversionRow]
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
    | type[LoanExitRow]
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


def to_rights_move(row: SubscriptionRightRow) -> RightsMove:
    return RightsMove(
        day=row.move_date,
        ticker=row.ticker,
        kind=RightsMoveKind(row.kind),
        quantity=row.quantity,
        unit_price=None if row.unit_price is None else Money(row.unit_price, Currency.BRL),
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
