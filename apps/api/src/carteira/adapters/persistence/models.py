"""Tabelas do banco. Toda tabela com dado de usuário tem `user_id` (regra sql.md)."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from carteira.adapters.persistence.db import Base


class _Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class UserRow(_Timestamps, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # E-mail normalizado (minúsculo, sem espaços); P1 para log, nunca logado.
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))


class SessionRow(_Timestamps, Base):
    __tablename__ = "sessions"
    __table_args__ = (Index(None, "user_id"),)

    # SHA-256 do token do cookie; o token em si nunca é gravado.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ImportRow(_Timestamps, Base):
    __tablename__ = "imports"
    __table_args__ = (UniqueConstraint("user_id", "file_sha256"), Index(None, "user_id"))

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(32))
    file_name: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64))
    trades_read: Mapped[int] = mapped_column(Integer)
    trades_inserted: Mapped[int] = mapped_column(Integer)


class TradeRow(_Timestamps, Base):
    __tablename__ = "trades"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key"),
        Index(None, "user_id", "trade_date"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_not_negative"),
        CheckConstraint("fees >= 0", name="fees_not_negative"),
        CheckConstraint("side IN ('buy', 'sell')", name="side_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    import_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("imports.id", ondelete="SET NULL")
    )
    trade_date: Mapped[date] = mapped_column(Date)
    ticker: Mapped[str] = mapped_column(String(12))
    side: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    fees: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    currency: Mapped[str] = mapped_column(String(3))
    dedupe_key: Mapped[str] = mapped_column(String(64))


# Valores aceitos nas colunas de enum (espelham os StrEnum do domínio).
_ASSET_CLASSES = "('acoes', 'fiis', 'etfs', 'bdrs', 'stocks', 'etfs_exterior', 'reits', 'outros')"
_INCOME_KINDS = "('dividendo', 'jcp', 'rendimento', 'outro')"
_CURRENCIES = "('BRL', 'USD')"


class AssetClassRow(_Timestamps, Base):
    """Classe escolhida pela pessoa para um ativo (sem linha = vale a sugestão).

    Não é o cadastro de ativos (tabela de referência global, sem `user_id`, regra sql.md):
    é a preferência de cada usuário.
    """

    __tablename__ = "user_asset_classes"
    __table_args__ = (
        CheckConstraint(f"asset_class IN {_ASSET_CLASSES}", name="asset_class_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    asset_class: Mapped[str] = mapped_column(String(24))


class AllocationTargetRow(_Timestamps, Base):
    """Meta (%) de uma classe dentro do patrimônio de uma moeda."""

    __tablename__ = "allocation_targets"
    __table_args__ = (
        CheckConstraint("target_pct >= 0 AND target_pct <= 100", name="target_pct_range"),
        CheckConstraint(f"asset_class IN {_ASSET_CLASSES}", name="asset_class_valid"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    asset_class: Mapped[str] = mapped_column(String(24), primary_key=True)
    target_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class IncomeEventRow(_Timestamps, Base):
    """Provento recebido. `import_id` nulo = lançado à mão; desfazer a importação apaga."""

    __tablename__ = "income_events"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key"),
        Index(None, "user_id", "pay_date"),
        Index(None, "import_id"),  # desfazer a importação apaga em cascata sem varrer
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("quantity IS NULL OR quantity > 0", name="quantity_positive"),
        CheckConstraint(f"kind IN {_INCOME_KINDS}", name="kind_valid"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint("ex_date IS NULL OR ex_date <= pay_date", name="ex_date_before_payment"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    import_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE")
    )
    ticker: Mapped[str] = mapped_column(String(12))
    kind: Mapped[str] = mapped_column(String(16))
    pay_date: Mapped[date] = mapped_column(Date)
    ex_date: Mapped[date | None] = mapped_column(Date)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    currency: Mapped[str] = mapped_column(String(3))
    dedupe_key: Mapped[str] = mapped_column(String(64))


class AuditEventRow(_Timestamps, Base):
    """O que mudou na conta e quando (sem valores). Apagar a conta apaga junto."""

    __tablename__ = "audit_events"
    __table_args__ = (Index(None, "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    action: Mapped[str] = mapped_column(String(48))
    detail: Mapped[str] = mapped_column(String(200))
