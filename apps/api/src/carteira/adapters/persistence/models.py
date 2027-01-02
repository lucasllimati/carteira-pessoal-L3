"""Tabelas do banco. Toda tabela com dado de usuário tem `user_id` (regra sql.md)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from carteira.adapters.persistence.db import Base


class _Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class UserRow(_Timestamps, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("dollar_below > 0", name="dollar_below_positive"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # E-mail normalizado (minúsculo, sem espaços); P1 para log, nunca logado.
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    # Chave de dados (DEK) da pessoa, embrulhada pela chave mestra (core/crypto.py); criada
    # na primeira vez que um campo dela precisa ser cifrado.
    data_key: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Abre a tela Administração (ADR 0033). Só a linha de comando do servidor muda.
    is_admin: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # O aviso no celular pode dizer quem deve e quanto (desligado de fábrica).
    notice_details: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # Avisar no celular quando o dólar chegar a este valor ou menos; nulo = não avisar.
    dollar_below: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))


class SessionRow(_Timestamps, Base):
    __tablename__ = "sessions"
    __table_args__ = (Index(None, "user_id"),)

    # SHA-256 do token do cookie; o token em si nunca é gravado.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Nome da sessão na API ("Aparelhos conectados"): o hash do token nunca sai do servidor.
    id: Mapped[uuid.UUID] = mapped_column(
        default=uuid.uuid4, server_default=text("gen_random_uuid()"), unique=True
    )
    # Atualizado no máximo uma vez por hora (`SessionRepository.touch`).
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Rótulo de lista fixa (`core/devices.py`), nunca o User-Agent inteiro.
    device: Mapped[str | None] = mapped_column(String(40))
    # Até quando a Administração está liberada nesta sessão (senha e código conferidos).
    admin_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserTotpRow(_Timestamps, Base):
    """Verificação em duas etapas (TOTP). Sem `enabled_at`, o cadastro está pendente."""

    __tablename__ = "user_totp"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Segredo cifrado com a chave da pessoa (AES-256-GCM, contexto da coluna e da pessoa).
    secret: Mapped[bytes] = mapped_column(LargeBinary)
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Último passo de tempo aceito: o mesmo código não entra duas vezes.
    last_step: Mapped[int | None] = mapped_column(BigInteger)


class RecoveryCodeRow(_Timestamps, Base):
    """Código de recuperação do 2FA: só o HMAC com chave derivada da mestra (aparece uma
    vez na tela)."""

    __tablename__ = "user_recovery_codes"
    __table_args__ = (Index(None, "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    code_hash: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordResetTokenRow(_Timestamps, Base):
    """Link de redefinição de senha gerado pelo administrador: uso único e curto (ADR 0010)."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (Index(None, "user_id"),)

    # SHA-256 do token do link; o token em si nunca é gravado.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InviteRow(_Timestamps, Base):
    """Convite de uso único para abrir uma conta, emitido por quem administra o servidor."""

    __tablename__ = "invites"

    # SHA-256 do token do convite; o token em si nunca é gravado.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginChallengeRow(_Timestamps, Base):
    """Segunda etapa do login com 2FA: desafio curto (cookie HttpOnly), poucas tentativas."""

    __tablename__ = "login_challenges"
    __table_args__ = (
        Index(None, "user_id"),
        CheckConstraint("attempts >= 0", name="attempts_not_negative"),
    )

    # SHA-256 do token do cookie; o token em si nunca é gravado.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")


class PasskeyRow(_Timestamps, Base):
    """Passkey (credencial WebAuthn) da pessoa: só a chave pública, nunca um segredo.

    O `credential_id` é único no banco inteiro: a mesma credencial nunca vale para duas
    pessoas (ADR 0022).
    """

    __tablename__ = "passkeys"
    __table_args__ = (
        Index(None, "user_id"),
        UniqueConstraint("credential_id"),
        CheckConstraint("sign_count >= 0", name="sign_count_not_negative"),
        CheckConstraint("octet_length(credential_id) <= 1023", name="credential_id_size"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    credential_id: Mapped[bytes] = mapped_column(LargeBinary)
    # Chave pública COSE (CBOR), como o autenticador entregou no cadastro.
    public_key: Mapped[bytes] = mapped_column(LargeBinary)
    # Contador de assinaturas: um valor que não sobe indica cópia da credencial.
    sign_count: Mapped[int] = mapped_column(BigInteger)
    name: Mapped[str] = mapped_column(String(60))
    # Sincronizada na nuvem do aparelho (flag BE), só para mostrar na tela.
    backed_up: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasskeyChallengeRow(_Timestamps, Base):
    """Desafio de uso único de um cadastro ou login com passkey (5 min).

    O token vai num cookie HttpOnly; o banco guarda só o SHA-256 dele, ao lado do
    desafio aleatório que o navegador assina. Cadastro leva a pessoa; login, não.
    """

    __tablename__ = "passkey_challenges"
    __table_args__ = (
        Index(None, "user_id"),
        Index(None, "expires_at"),
        CheckConstraint("purpose IN ('register', 'login')", name="purpose_valid"),
        CheckConstraint("(purpose = 'login') = (user_id IS NULL)", name="owner_matches_purpose"),
    )

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(8))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    challenge: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PhoneDeviceRow(_Timestamps, Base):
    """Aparelho que recebe os avisos (ADR 0038): o endereço que o navegador deu para ele."""

    __tablename__ = "phone_devices"
    __table_args__ = (Index(None, "user_id"), UniqueConstraint("endpoint"))

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    endpoint: Mapped[str] = mapped_column(String(1000))
    label: Mapped[str | None] = mapped_column(String(60))
    # Avisar também preço teto e P/VP: manda os códigos acompanhados ao provedor de cotações.
    prices: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # O dia da última conferência: uma por dia, mesmo com vários processos.
    checked_on: Mapped[date | None] = mapped_column(Date)


class PhoneNoticeRow(Base):
    """Aviso já mandado: não repete, e é daqui que o aparelho lê o texto. `title` nunca tem
    nomes nem valores; `detail` tem, cifrado, e só existe se a pessoa ligou a opção."""

    __tablename__ = "phone_notices"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    url: Mapped[str] = mapped_column(String(60))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    detail: Mapped[bytes | None] = mapped_column(LargeBinary)


class PortfolioRow(_Timestamps, Base):
    """Carteira de uma pessoa. Uma só é a principal (índice único parcial): a do imposto."""

    __tablename__ = "portfolios"
    __table_args__ = (
        # Alvo das FKs compostas: uma linha só aponta para carteira da mesma pessoa.
        UniqueConstraint("user_id", "id"),
        Index(
            "uq_portfolios__user_id_main",
            "user_id",
            unique=True,
            postgresql_where=text("is_main"),
        ),
        CheckConstraint("char_length(name) BETWEEN 1 AND 60", name="name_length"),
        CheckConstraint(
            "exterior_target_pct IS NULL OR exterior_target_pct BETWEEN 0 AND 100",
            name="exterior_target_pct_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    is_main: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Meta (%) da parte em dólar (exterior); o resto é Brasil. Vazio = sem meta.
    exterior_target_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


class ImportRow(_Timestamps, Base):
    __tablename__ = "imports"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "file_sha256"),
        # Alvo das FKs compostas (carteira, importação) das linhas importadas.
        UniqueConstraint("portfolio_id", "id"),
        Index(None, "user_id", "portfolio_id"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Carteira dona da linha (FK composta: sempre uma carteira da mesma pessoa).
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    source: Mapped[str] = mapped_column(String(32))
    file_name: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64))
    trades_read: Mapped[int] = mapped_column(Integer)
    trades_inserted: Mapped[int] = mapped_column(Integer)


class TradeRow(_Timestamps, Base):
    __tablename__ = "trades"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "dedupe_key"),
        # Alvo da FK composta das taxas de nota.
        UniqueConstraint("portfolio_id", "id"),
        Index(None, "user_id", "portfolio_id", "trade_date"),
        Index(None, "user_id", "portfolio_id", "ticker"),
        Index(None, "import_id"),  # desfazer a importação não varre a tabela
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        # A importação é da mesma carteira (desfazer nunca apaga linha de outra).
        ForeignKeyConstraint(
            ["portfolio_id", "import_id"],
            ["imports.portfolio_id", "imports.id"],
            ondelete="SET NULL (import_id)",
        ),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_not_negative"),
        CheckConstraint("fees >= 0", name="fees_not_negative"),
        CheckConstraint("side IN ('buy', 'sell')", name="side_valid"),
        CheckConstraint("currency IN ('BRL', 'USD')", name="currency_valid"),
        CheckConstraint(
            "side = 'sell' OR NOT is_shortfall_accepted", name="shortfall_only_on_sales"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Carteira dona da linha (FK composta: sempre uma carteira da mesma pessoa).
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    import_id: Mapped[uuid.UUID | None] = mapped_column()
    trade_date: Mapped[date] = mapped_column(Date)
    ticker: Mapped[str] = mapped_column(String(12))
    # Código com que a linha entrou, quando o de hoje é outro (troca de código, ADR 0013).
    ticker_before: Mapped[str | None] = mapped_column(String(12))
    side: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    fees: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    currency: Mapped[str] = mapped_column(String(3))
    dedupe_key: Mapped[str] = mapped_column(String(64))
    # Data da liquidação (extrato de Movimentação), não do pregão: o mês do IR fica como
    # estimativa até outra fonte (Excel de Negociação, modelo, lançamento) trazer o pregão.
    is_settlement_date: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Corretora ou banco da operação: digitado ou da coluna "Instituição" da B3.
    institution: Mapped[str | None] = mapped_column(String(80))
    # Venda que a pessoa lançou mesmo maior que a posição, para corrigir depois.
    is_shortfall_accepted: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Linha do arquivo corrigida pela pessoa (mantém `import_id` e `dedupe_key`).
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# Valores aceitos nas colunas de enum (espelham os StrEnum do domínio).
_ASSET_CLASSES = (
    "('acoes', 'fiis', 'etfs', 'bdrs', 'stocks', 'etfs_exterior', 'reits', "
    "'renda_fixa', 'tesouro', 'fundos', 'cripto', 'caixa', 'outros')"
)
_EVENT_KINDS = "('split', 'reverse_split', 'bonus', 'subscription', 'amortization')"
_HOLDING_ENTRY_KINDS = "('deposit', 'withdrawal', 'balance', 'close')"
_RIGHTS_MOVE_KINDS = "('received', 'bought', 'sold', 'exercised', 'lapsed', 'receipt', 'converted')"
_INDEX_SERIES = "('cdi', 'selic')"
_INDEX_KINDS = "('prefixed', 'cdi', 'ipca', 'selic')"
_TAX_REGIMES = "('regressive', 'exempt', 'flat')"
_TREASURY_BONDS = (
    "('selic', 'prefixado', 'prefixado_juros', 'ipca', 'ipca_juros', 'igpm_juros', "
    "'renda_mais', 'educa_mais')"
)
_INCOME_KINDS = "('dividendo', 'jcp', 'rendimento', 'outro')"
_INCOME_ORIGINS = "('manual', 'import', 'auto')"
_CURRENCIES = "('BRL', 'USD')"


class CustomClassRow(_Timestamps, Base):
    """Classe criada pela pessoa (ADR 0035): nome livre, moeda e a classe-base, que manda no
    imposto. Por pessoa; vale em todas as carteiras."""

    __tablename__ = "user_custom_classes"
    __table_args__ = (
        # Alvo das FKs compostas: ativo, investimento e meta só apontam para classe da pessoa.
        UniqueConstraint("user_id", "id"),
        UniqueConstraint("user_id", "currency", "name"),
        CheckConstraint(f"base_class IN {_ASSET_CLASSES}", name="base_class_valid"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(40))
    currency: Mapped[str] = mapped_column(String(3))
    base_class: Mapped[str] = mapped_column(String(24))


class CustomClassTargetRow(_Timestamps, Base):
    """Meta (%) de uma classe criada pela pessoa, por carteira. Soma 100% junto com as metas
    das classes fixas (`allocation_targets`) da mesma moeda."""

    __tablename__ = "custom_class_targets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["user_id", "custom_class_id"],
            ["user_custom_classes.user_id", "user_custom_classes.id"],
            ondelete="CASCADE",
        ),
        Index(None, "user_id", "portfolio_id"),
        CheckConstraint("target_pct >= 0 AND target_pct <= 100", name="target_pct_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    custom_class_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    target_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class AssetClassRow(_Timestamps, Base):
    """Classe escolhida pela pessoa para um ativo (sem linha = vale a sugestão).

    Não é o cadastro de ativos (tabela de referência global, sem `user_id`, regra sql.md):
    é a preferência de cada usuário.
    """

    __tablename__ = "user_asset_classes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "custom_class_id"],
            ["user_custom_classes.user_id", "user_custom_classes.id"],
            ondelete="SET NULL (custom_class_id)",
        ),
        CheckConstraint(f"asset_class IN {_ASSET_CLASSES}", name="asset_class_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    asset_class: Mapped[str] = mapped_column(String(24))
    # Classe criada pela pessoa; `asset_class` guarda a base dela.
    custom_class_id: Mapped[uuid.UUID | None] = mapped_column()


class AssetProfileRow(_Timestamps, Base):
    """Cadastro do ativo para a distribuição (plano 2026-11-28-asset-distribution): setor
    (ramo), segmento, gestora e região escolhida (nula = automática pela classe e moeda).
    Por pessoa, como a classe; sugerido pela B3 (ADR 0012) ou digitado."""

    __tablename__ = "user_asset_profiles"
    __table_args__ = (
        CheckConstraint(
            "region IS NULL OR region IN ('nacional', 'internacional')", name="region_valid"
        ),
        CheckConstraint(
            "annual_fee_pct IS NULL OR (annual_fee_pct >= 0 AND annual_fee_pct <= 20)",
            name="annual_fee_range",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    sector: Mapped[str | None] = mapped_column(String(60))
    segment: Mapped[str | None] = mapped_column(String(60))
    # Categoria da pessoa (nome livre): só agrupa a distribuição. Imposto e metas seguem a classe.
    category: Mapped[str | None] = mapped_column(String(40))
    manager: Mapped[str | None] = mapped_column(String(80))
    # Administrador (fundos): da CVM (ADR 0012) ou digitado.
    administrator: Mapped[str | None] = mapped_column(String(80))
    region: Mapped[str | None] = mapped_column(String(13))
    # Ficha do IRPF: CNPJ (14 posições, sem pontuação) e razão social da empresa ou do
    # fundo. Dado público; da lista fixa, da CVM, da B3 ou digitado.
    cnpj: Mapped[str | None] = mapped_column(String(14))
    legal_name: Mapped[str | None] = mapped_column(String(120))
    # Anotação livre da tela do ativo (por que comprou, o que acompanhar). Texto simples,
    # como a nota da watchlist: o servidor recusa número de conta, cartão e CPF.
    notes: Mapped[str | None] = mapped_column(String(1000))
    # Taxa de administração ao ano (%), do regulamento do fundo, digitada (ideia A4).
    annual_fee_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))


class PurchaseReasonRow(_Timestamps, Base):
    """Diário de decisões: por que a pessoa comprou, vendeu ou manteve um ativo, o que a faria
    sair, e quando rever. Decisão em espera (`state = waiting`) só vale depois de `wait_until`.
    Texto simples, como a anotação do ativo: o servidor recusa número de conta, cartão e CPF."""

    __tablename__ = "purchase_reasons"
    __table_args__ = (
        Index(None, "user_id"),
        CheckConstraint("action IN ('buy', 'sell', 'hold')", name="action_valid"),
        CheckConstraint("state IN ('done', 'waiting', 'dropped')", name="state_valid"),
        CheckConstraint("state <> 'waiting' OR wait_until IS NOT NULL", name="waiting_has_day"),
        CheckConstraint(
            "verdict IS NULL OR verdict IN ('right', 'partly', 'wrong')", name="verdict_valid"
        ),
        CheckConstraint("(verdict IS NULL) = (reviewed_on IS NULL)", name="review_complete"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    ticker: Mapped[str] = mapped_column(String(12))
    bought_on: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(500))
    reread_on: Mapped[date] = mapped_column(Date)
    action: Mapped[str] = mapped_column(String(4), server_default="buy")
    state: Mapped[str] = mapped_column(String(7), server_default="done")
    wait_until: Mapped[date | None] = mapped_column(Date)
    exit_rule: Mapped[str | None] = mapped_column(String(300))
    verdict: Mapped[str | None] = mapped_column(String(6))
    lesson: Mapped[str | None] = mapped_column(String(500))
    reviewed_on: Mapped[date | None] = mapped_column(Date)


class TickerAliasRow(_Timestamps, Base):
    """Troca de código (de-para), ADR 0013: o mesmo papel passou a negociar com outro
    código, 1 para 1. Por pessoa; vale para todas as carteiras e para importações futuras."""

    __tablename__ = "ticker_aliases"
    __table_args__ = (CheckConstraint("old_ticker <> new_ticker", name="different_codes"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    old_ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    new_ticker: Mapped[str] = mapped_column(String(12))


class AssetGroupRow(_Timestamps, Base):
    """Código agrupado à mão (ADR 0029): nos totais de proventos, `ticker` conta com
    `parent_ticker`; `parent_ticker` igual a `ticker` = fica separado do automático. Por
    pessoa; vale em todas as carteiras. Só a visão muda: nada no ledger é alterado."""

    __tablename__ = "asset_groups"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    parent_ticker: Mapped[str] = mapped_column(String(12))


class AllocationTargetRow(_Timestamps, Base):
    """Meta (%) de uma classe dentro do patrimônio de uma moeda."""

    __tablename__ = "allocation_targets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        Index(None, "user_id", "portfolio_id"),
        CheckConstraint("target_pct >= 0 AND target_pct <= 100", name="target_pct_range"),
        CheckConstraint(f"asset_class IN {_ASSET_CLASSES}", name="asset_class_valid"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Carteira dona da linha (FK composta: sempre uma carteira da mesma pessoa).
    portfolio_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    asset_class: Mapped[str] = mapped_column(String(24), primary_key=True)
    target_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class AssetSettingsRow(_Timestamps, Base):
    """Preço teto e meta dentro da classe que a pessoa definiu para um ativo.

    `currency` é a moeda do ativo quando a linha foi gravada (o teto anda com ela).
    A meta guarda a classe a que pertence: se a classe do ativo mudar, a meta antiga
    deixa de valer. Linha sem teto e sem meta é apagada.
    """

    __tablename__ = "user_asset_settings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "target_custom_class_id"],
            ["user_custom_classes.user_id", "user_custom_classes.id"],
            ondelete="SET NULL (target_custom_class_id)",
        ),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        Index(None, "user_id", "portfolio_id"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint(
            "ceiling_price IS NULL OR ceiling_price > 0", name="ceiling_price_positive"
        ),
        CheckConstraint(
            f"target_class IS NULL OR target_class IN {_ASSET_CLASSES}", name="target_class_valid"
        ),
        CheckConstraint(
            "target_pct IS NULL OR (target_pct >= 0 AND target_pct <= 100)",
            name="target_pct_range",
        ),
        CheckConstraint("(target_class IS NULL) = (target_pct IS NULL)", name="target_complete"),
        CheckConstraint(
            "target_custom_class_id IS NULL OR target_class IS NOT NULL",
            name="target_custom_has_base",
        ),
        CheckConstraint("ceiling_price IS NOT NULL OR target_pct IS NOT NULL", name="not_empty"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Carteira dona da linha (FK composta: sempre uma carteira da mesma pessoa).
    portfolio_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    currency: Mapped[str] = mapped_column(String(3))
    ceiling_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    target_class: Mapped[str | None] = mapped_column(String(24))
    target_custom_class_id: Mapped[uuid.UUID | None] = mapped_column()
    target_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


class AssetGoalRow(_Timestamps, Base):
    """Meta por ativo, uma linha por etapa: quantidade ou valor a alcançar.

    As etapas de um ativo têm o mesmo tipo (a aplicação troca todas juntas). O progresso
    não é gravado: vem do ledger e do preço de hoje.
    """

    __tablename__ = "asset_goals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        Index(None, "user_id", "portfolio_id"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint("kind IN ('quantity', 'value')", name="kind_valid"),
        CheckConstraint("target > 0", name="target_positive"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    target: Mapped[Decimal] = mapped_column(Numeric(28, 10), primary_key=True)
    currency: Mapped[str] = mapped_column(String(3))
    kind: Mapped[str] = mapped_column(String(8))


class ContributionPlanRow(_Timestamps, Base):
    """Quanto a pessoa quer aportar por mês na carteira, a partir de `start_month`.

    Uma linha por mudança de plano: os meses passados seguem com o que foi combinado.
    Zero = sem plano daquele mês em diante. O que foi feito não é gravado: vem do ledger
    e dos investimentos pelo valor.
    """

    __tablename__ = "contribution_plans"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        Index(None, "user_id", "portfolio_id"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint("monthly_amount >= 0", name="monthly_amount_not_negative"),
        CheckConstraint("EXTRACT(DAY FROM start_month) = 1", name="start_month_first_day"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    start_month: Mapped[date] = mapped_column(Date, primary_key=True)
    monthly_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))


class DollarConversionRow(_Timestamps, Base):
    """Reais que viraram dólares na corretora (`buy`), ou a volta (`sell`), do comprovante.

    `brl` é tudo o que saiu do banco, com IOF e taxa, ou o que chegou nele. O saldo e o que
    ela custou a mais que o dólar oficial são calculados na leitura.
    """

    __tablename__ = "dollar_conversions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["user_id", "entry_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="SET NULL (entry_id)",
        ),
        Index(None, "user_id", "portfolio_id"),
        UniqueConstraint("entry_id"),  # um lançamento paga uma conversão só
        CheckConstraint("side IN ('buy', 'sell')", name="side_valid"),
        CheckConstraint("brl > 0 AND usd > 0", name="amounts_positive"),
        CheckConstraint("iof >= 0 AND fee >= 0", name="costs_not_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    converted_on: Mapped[date] = mapped_column(Date)
    side: Mapped[str] = mapped_column(String(4))
    brl: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    usd: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    iof: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    fee: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    institution: Mapped[str | None] = mapped_column(String(80))
    # O lançamento do banco que pagou ou recebeu, se a pessoa ligou.
    entry_id: Mapped[uuid.UUID | None] = mapped_column()


class PortfolioShareRow(_Timestamps, Base):
    """Acesso só de leitura a uma carteira dado a outra conta (ADR 0018).

    `user_id` é quem dá o acesso (dono da carteira); `viewer_id` é quem pode ver.
    """

    __tablename__ = "portfolio_shares"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        UniqueConstraint("portfolio_id", "viewer_id"),
        Index(None, "user_id"),
        Index(None, "viewer_id"),
        CheckConstraint("viewer_id <> user_id", name="viewer_is_someone_else"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    viewer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Buscar cotações na visão manda os códigos do dono a um terceiro: só se ele deixar.
    allow_quotes: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Totais do mês em Finanças (ADR 0026): são da pessoa, não da carteira; só se ela deixar.
    allow_finance: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Relatório do mês (ADR 0047): patrimônio mês a mês e metas; só se ela deixar.
    allow_report: Mapped[bool] = mapped_column(Boolean, server_default="false")
    last_viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IncomeEventRow(_Timestamps, Base):
    """Provento. `origin`: `manual` (lançado à mão), `import` (arquivo; desfazer a
    importação apaga) ou `auto` (estimado: do anúncio público da B3, ADR 0011,
    ou, com `per_share`, do histórico do Yahoo, ADR 0025)."""

    __tablename__ = "income_events"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "dedupe_key"),
        Index(None, "user_id", "portfolio_id", "pay_date"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        # A importação é da mesma carteira (desfazer nunca apaga linha de outra).
        ForeignKeyConstraint(
            ["portfolio_id", "import_id"],
            ["imports.portfolio_id", "imports.id"],
            ondelete="CASCADE",
        ),
        Index(None, "import_id"),  # desfazer a importação apaga em cascata sem varrer
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("quantity IS NULL OR quantity > 0", name="quantity_positive"),
        CheckConstraint(f"kind IN {_INCOME_KINDS}", name="kind_valid"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint("ex_date IS NULL OR ex_date <= pay_date", name="ex_date_before_payment"),
        CheckConstraint(f"origin IN {_INCOME_ORIGINS}", name="origin_valid"),
        CheckConstraint("gross_amount IS NULL OR gross_amount >= amount", name="gross_not_below"),
        # Por cota (ADR 0023; estimado do Yahoo, ADR 0025): com data com e quantidade,
        # para poder refazer. Nunca no do extrato.
        CheckConstraint(
            "per_share IS NULL OR (per_share > 0 AND origin IN ('manual', 'auto') "
            "AND ex_date IS NOT NULL AND quantity IS NOT NULL)",
            name="per_share_followed",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Carteira dona da linha (FK composta: sempre uma carteira da mesma pessoa).
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    import_id: Mapped[uuid.UUID | None] = mapped_column()
    ticker: Mapped[str] = mapped_column(String(12))
    # Código com que a linha entrou, quando o de hoje é outro (troca de código, ADR 0013).
    ticker_before: Mapped[str | None] = mapped_column(String(12))
    kind: Mapped[str] = mapped_column(String(16))
    pay_date: Mapped[date] = mapped_column(Date)
    ex_date: Mapped[date | None] = mapped_column(Date)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    currency: Mapped[str] = mapped_column(String(3))
    dedupe_key: Mapped[str] = mapped_column(String(64))
    origin: Mapped[str] = mapped_column(String(8), server_default="manual")
    # Valor bruto (antes do IRRF): nos estimados e no provento em dólar lançado com o
    # imposto retido lá fora (Lei 14.754/2023, art. 4º). O líquido fica em `amount`.
    gross_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    # Valor por cota do lançado à mão (ADR 0023) e do estimado do Yahoo (ADR 0025):
    # `amount` = por cota vezes a posição na data com.
    per_share: Mapped[Decimal | None] = mapped_column(Numeric(20, 10))
    # Provento corrigido pela pessoa (o do arquivo mantém `import_id` e `dedupe_key`).
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Reembolso de ação alugada (extrato da B3 ou lançado à mão).
    reimbursement: Mapped[bool] = mapped_column(Boolean, server_default="false")


class IncomeAutoDismissalRow(_Timestamps, Base):
    """Provento estimado que a pessoa excluiu (ADR 0011): a próxima busca na B3 não o
    traz de volta. Guarda só a chave do anúncio (hash), sem ativo nem valor."""

    __tablename__ = "income_auto_dismissals"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "dedupe_key"),
        Index(None, "user_id"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    dedupe_key: Mapped[str] = mapped_column(String(64))


class IssueConfirmationRow(_Timestamps, Base):
    """Aviso da central que a pessoa conferiu e confirmou ("está certo assim"): some até o
    lançamento mudar. Guarda o tipo, o id da negociação ou do provento e a impressão do
    aviso (data, valor, quantidade); se o lançamento for editado, a impressão muda e o
    aviso volta."""

    __tablename__ = "issue_confirmations"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "kind", "ref_id"),
        Index(None, "user_id"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        CheckConstraint(
            "kind IN ('price_outlier', 'value_outlier', 'income_without_position', "
            "'income_quantity_mismatch', 'round_trip', 'loan_return')",
            name="kind_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    kind: Mapped[str] = mapped_column(String(32))
    ref_id: Mapped[uuid.UUID] = mapped_column()
    fingerprint: Mapped[str] = mapped_column(String(200))


class IncomeAnnouncementRow(_Timestamps, Base):
    """Provento anunciado na B3 cuja data com ainda não tinha passado na última busca: é
    o que a agenda mostra. Cada busca troca as linhas dos códigos respondidos. Não é
    provento da pessoa (a quantidade só se sabe na data com)."""

    __tablename__ = "income_announcements"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "dedupe_key"),
        Index(None, "user_id"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        CheckConstraint("rate > 0", name="rate_positive"),
        CheckConstraint(f"kind IN {_INCOME_KINDS}", name="kind_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    ticker: Mapped[str] = mapped_column(String(12))
    kind: Mapped[str] = mapped_column(String(16))
    rate: Mapped[Decimal] = mapped_column(Numeric(24, 12))  # bruto por ação ou cota, em reais
    com_date: Mapped[date] = mapped_column(Date)
    pay_date: Mapped[date] = mapped_column(Date)
    approved_on: Mapped[date | None] = mapped_column(Date)
    dedupe_key: Mapped[str] = mapped_column(String(64))


class JcpApprovalRow(_Timestamps, Base):
    """Data de aprovação de um JCP no anúncio público da B3, por pessoa (dúvida 18): o IRPF
    agrupa o JCP pelo ano do crédito quando a tem. Dado público (sem valor nem quantidade);
    gravado a cada busca de proventos e mantido depois do pagamento."""

    __tablename__ = "jcp_approvals"
    __table_args__ = (
        UniqueConstraint("user_id", "ticker", "pay_date"),
        CheckConstraint("approved_on <= pay_date", name="approved_before_payment"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    ticker: Mapped[str] = mapped_column(String(12))
    pay_date: Mapped[date] = mapped_column(Date)
    approved_on: Mapped[date] = mapped_column(Date)


class ImportExclusionRow(_Timestamps, Base):
    """Linha de arquivo que a pessoa excluiu (negociação, provento, evento ou movimento de
    renda fixa): importar de
    novo, ou outro arquivo com a mesma linha, não a traz de volta. Só a chave (hash), sem
    valor."""

    __tablename__ = "import_exclusions"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "kind", "dedupe_key"),
        Index(None, "user_id"),
        CheckConstraint("kind IN ('trade', 'income', 'event', 'fixed')", name="kind_valid"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    kind: Mapped[str] = mapped_column(String(6))
    dedupe_key: Mapped[str] = mapped_column(String(64))


class LendingSettlementRow(_Timestamps, Base):
    """Liquidação de um contrato de aluguel lida de uma nota (carteira). Nem o PDF nem o
    número do contrato são guardados; valores com o sinal impresso na nota."""

    __tablename__ = "lending_settlements"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "dedupe_key"),
        Index(None, "user_id", "portfolio_id"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        CheckConstraint(
            "quantity_original >= 0 AND quantity_settled >= 0 AND quantity_open >= 0",
            name="quantities_not_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    note_number: Mapped[str] = mapped_column(String(15))
    contract_ref: Mapped[str] = mapped_column(String(64))
    dedupe_key: Mapped[str] = mapped_column(String(64))
    lender: Mapped[bool] = mapped_column(Boolean)
    ticker: Mapped[str] = mapped_column(String(12))
    opened_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    settled_on: Mapped[date] = mapped_column(Date)
    rate: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    quantity_original: Mapped[int] = mapped_column(BigInteger)
    quantity_settled: Mapped[int] = mapped_column(BigInteger)
    quantity_open: Mapped[int] = mapped_column(BigInteger)
    contract_value: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    settlement_value: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    gross: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    emoluments: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    withheld: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    execution: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    clearing: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    broker_tax: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    net: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    file_name: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64))


class BrokerageNoteRow(_Timestamps, Base):
    """Nota de corretagem aplicada a uma carteira (ADR 0017). O PDF não é guardado: só o
    número, as datas, os totais e o SHA-256 do arquivo."""

    __tablename__ = "brokerage_notes"
    __table_args__ = (
        CheckConstraint(
            "rights_left_out >= 0 AND left_out >= rights_left_out", name="left_out_counts"
        ),
        UniqueConstraint("portfolio_id", "dedupe_key"),
        # Alvo da FK composta (carteira, nota) das taxas gravadas.
        UniqueConstraint("portfolio_id", "id"),
        Index(None, "user_id", "portfolio_id"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        CheckConstraint("costs >= 0", name="costs_not_negative"),
        CheckConstraint("withheld >= 0", name="withheld_not_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    number: Mapped[str] = mapped_column(String(15))
    trade_date: Mapped[date] = mapped_column(Date)
    settlement_date: Mapped[date] = mapped_column(Date)
    costs: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    withheld: Mapped[Decimal] = mapped_column(Numeric(20, 2))  # IRRF informado na nota
    file_name: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64))
    dedupe_key: Mapped[str] = mapped_column(String(64))
    # Linhas que a pessoa não aplicou (não encontradas ou direitos de subscrição, que a
    # carteira ainda não guarda): a lista marca a nota como pendente (ADR 0028, 0056).
    left_out: Mapped[int] = mapped_column(Integer, server_default="0")
    rights_left_out: Mapped[int] = mapped_column(Integer, server_default="0")


class BrokerageNoteFeeRow(_Timestamps, Base):
    """O que uma nota mudou num lançamento, com o valor anterior, para poder desfazer."""

    __tablename__ = "brokerage_note_fees"
    __table_args__ = (
        UniqueConstraint("trade_id"),  # um lançamento recebe as taxas de uma nota só
        Index(None, "user_id", "portfolio_id", "note_id"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["portfolio_id", "note_id"],
            ["brokerage_notes.portfolio_id", "brokerage_notes.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["portfolio_id", "trade_id"], ["trades.portfolio_id", "trades.id"], ondelete="CASCADE"
        ),
        CheckConstraint("previous_fees >= 0", name="previous_fees_not_negative"),
        CheckConstraint("applied_fees >= 0", name="applied_fees_not_negative"),
        CheckConstraint("withheld >= 0", name="withheld_not_negative"),
        CheckConstraint(
            "(previous_quantity IS NULL) = (applied_quantity IS NULL) "
            "AND (previous_quantity IS NULL) = (previous_price IS NULL) "
            "AND (previous_quantity IS NULL) = (applied_price IS NULL)",
            name="adjusted_together",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    note_id: Mapped[uuid.UUID] = mapped_column()
    trade_id: Mapped[uuid.UUID] = mapped_column()
    previous_fees: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    applied_fees: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    previous_date: Mapped[date] = mapped_column(Date)
    applied_date: Mapped[date] = mapped_column(Date)  # o pregão da nota, se a data mudou
    previous_is_settlement: Mapped[bool] = mapped_column(Boolean)
    # Só nas vendas: a parte do lançamento no IRRF impresso na nota. Nulo: compra, ou nota
    # aplicada antes de o app guardar isso (o imposto segue estimado).
    withheld: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    # O lançamento foi criado pela nota (ADR 0028): desfazer a nota o apaga.
    is_created: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # A pessoa ligou à mão uma linha com outra quantidade ou preço e pediu os valores da
    # nota (ADR 0028): o antes e o depois, para desfazer. Nulos: a nota não os mudou.
    previous_quantity: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))
    applied_quantity: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))
    previous_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    applied_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))


class NoteTitleRow(_Timestamps, Base):
    """O código que a pessoa deu ao título de uma nota ("TAURUS ARMAS PN N2" → TASA4), para
    preencher e casar as próximas notas (ADR 0028). Por pessoa; só nome de empresa."""

    __tablename__ = "note_titles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    title: Mapped[str] = mapped_column(String(120), primary_key=True)  # `title_key`
    ticker: Mapped[str] = mapped_column(String(12))


_FINANCE_KINDS = "('checking', 'savings', 'cash', 'credit_card')"
_CATEGORY_KINDS = "('expense', 'income')"


class FinanceAccountRow(_Timestamps, Base):
    """Conta de Finanças (ADR 0014): corrente, poupança ou dinheiro, por pessoa.

    O número da conta nunca fica em claro: `number_last4` (4 últimos dígitos, cifrados
    com a chave da pessoa) e `number_mac` (HMAC do número, para reconhecer o OFX).
    `bank_balance` é o saldo que o último OFX trouxe, só para conferência."""

    __tablename__ = "finance_accounts"
    __table_args__ = (
        UniqueConstraint("user_id", "id"),
        UniqueConstraint("user_id", "name"),
        # Um número de conta (HMAC) em uma conta só da pessoa: o OFX acha a conta certa.
        Index(
            "uq_finance_accounts__user_id_number_mac",
            "user_id",
            "number_mac",
            unique=True,
            postgresql_where=text("number_mac IS NOT NULL"),
        ),
        CheckConstraint(f"kind IN {_FINANCE_KINDS}", name="kind_valid"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 60", name="name_length"),
        CheckConstraint(
            "(kind = 'credit_card') = (closing_day IS NOT NULL AND due_day IS NOT NULL)",
            name="card_days",
        ),
        CheckConstraint(
            "(closing_day IS NULL OR closing_day BETWEEN 1 AND 31) "
            "AND (due_day IS NULL OR due_day BETWEEN 1 AND 31)",
            name="card_days_range",
        ),
        CheckConstraint("credit_limit IS NULL OR credit_limit > 0", name="credit_limit_positive"),
        # A conta que paga a fatura é da mesma pessoa (FK composta, desde a 0031). Sem
        # ação no banco: a aplicação limpa o campo antes de apagar a conta pagadora.
        ForeignKeyConstraint(
            ["user_id", "payment_account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    institution: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(12))
    currency: Mapped[str] = mapped_column(String(3))
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(20, 2), server_default="0")
    opening_date: Mapped[date] = mapped_column(Date)
    number_last4: Mapped[bytes | None] = mapped_column(LargeBinary)
    number_mac: Mapped[str | None] = mapped_column(String(64))
    bank_balance: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    bank_balance_date: Mapped[date | None] = mapped_column(Date)
    is_archived: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Cartão de crédito (desde a 0021): dias de fechamento e vencimento (1 a 31; dia que
    # o mês não tem vira o último), limite e a conta que paga a fatura (da mesma pessoa,
    # conferida na aplicação; apagar a conta pagadora limpa o campo).
    closing_day: Mapped[int | None] = mapped_column(SmallInteger)
    due_day: Mapped[int | None] = mapped_column(SmallInteger)
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    payment_account_id: Mapped[uuid.UUID | None] = mapped_column()
    # Colunas da planilha (CSV/XLSX) desta conta, lembradas da última importação.
    table_mapping: Mapped[dict[str, object] | None] = mapped_column(JSONB)


_NATURES = "('essential', 'lifestyle', 'growth', 'giving', 'fees', 'owed')"


class FinanceCategoryRow(_Timestamps, Base):
    """Categoria de gasto ou receita da pessoa (as padrão entram no primeiro acesso)."""

    __tablename__ = "finance_categories"
    __table_args__ = (
        UniqueConstraint("user_id", "id"),
        UniqueConstraint("user_id", "kind", "name"),
        CheckConstraint(f"kind IN {_CATEGORY_KINDS}", name="kind_valid"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 40", name="name_length"),
        CheckConstraint(
            f"nature IS NULL OR (kind = 'expense' AND nature IN {_NATURES})", name="nature_valid"
        ),
        CheckConstraint(
            "pay_order IS NULL OR (kind = 'income' AND pay_order >= 0)", name="pay_order_valid"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(40))
    # Fora dos totais de gasto e receita (ex.: dinheiro que foi para investimentos); o
    # saldo da conta continua contando.
    is_neutral: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    # Para que serve o gasto (essencial, estilo de vida…); nulo = a pessoa não disse.
    nature: Mapped[str | None] = mapped_column(String(9))
    # Que renda paga os gastos primeiro (0 = a primeira); nulo = a ordem do app.
    pay_order: Mapped[int | None] = mapped_column(SmallInteger)


class FinanceSubcategoryRow(_Timestamps, Base):
    """Divisão opcional de uma categoria ("Ifood" em Alimentação). `nature` troca a da
    categoria; `is_fixed` já marca o lançamento como gasto fixo."""

    __tablename__ = "finance_subcategories"
    __table_args__ = (
        # Alvo da FK composta: a subcategoria do lançamento é sempre da categoria dele.
        UniqueConstraint("user_id", "category_id", "id"),
        UniqueConstraint("user_id", "category_id", "name"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 40", name="name_length"),
        CheckConstraint(f"nature IS NULL OR nature IN {_NATURES}", name="nature_valid"),
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    category_id: Mapped[uuid.UUID] = mapped_column()
    name: Mapped[str] = mapped_column(String(40))
    nature: Mapped[str | None] = mapped_column(String(9))
    is_fixed: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)


class FinanceImportRow(_Timestamps, Base):
    """Arquivo OFX importado numa conta (desfazer apaga os lançamentos dele)."""

    __tablename__ = "finance_imports"
    __table_args__ = (
        UniqueConstraint("user_id", "id"),
        UniqueConstraint("account_id", "file_sha256"),
        Index(None, "user_id"),
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID] = mapped_column()
    file_name: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64))
    rows_read: Mapped[int] = mapped_column(Integer)
    rows_inserted: Mapped[int] = mapped_column(Integer)
    # HMAC do número da conta que esta importação gravou (primeiro OFX): desfazer o
    # esquece, só se a conta ainda tiver esse número.
    saved_number_mac: Mapped[str | None] = mapped_column(String(64))
    # Saldo que o banco informou neste arquivo: desfazer volta ao das que sobrarem.
    bank_balance: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    bank_balance_date: Mapped[date | None] = mapped_column(Date)


class FinanceBankAccessRow(_Timestamps, Base):
    """As chaves da pessoa na Pluggy (Open Finance, ADR 0046), cifradas com a chave dela."""

    __tablename__ = "finance_bank_access"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    client_id: Mapped[bytes] = mapped_column(LargeBinary)
    client_secret: Mapped[bytes] = mapped_column(LargeBinary)


class FinanceBankLinkRow(_Timestamps, Base):
    """Uma conta do banco ligada a uma conta de Finanças. `since`: nada de antes é buscado.
    Os ids da Pluggy ficam cifrados; `external_mac` impede ligar a mesma conta duas vezes."""

    __tablename__ = "finance_bank_links"
    __table_args__ = (
        UniqueConstraint("user_id", "account_id"),
        UniqueConstraint("user_id", "external_mac"),
        CheckConstraint("status IN ('ok', 'renew', 'failed')", name="status_valid"),
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID] = mapped_column()
    item_id: Mapped[bytes] = mapped_column(LargeBinary)
    external_id: Mapped[bytes] = mapped_column(LargeBinary)
    external_mac: Mapped[str] = mapped_column(String(64))
    bank: Mapped[str] = mapped_column(String(60))
    since: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(6), server_default="ok", default="ok")
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # última leitura boa
    tried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FinanceBankBoxRow(_Timestamps, Base):
    """O total das caixinhas no banco, por taxa (ADR 0053). O banco não diz o nome delas: só
    os depósitos e a taxa. Trocado inteiro a cada leitura boa."""

    __tablename__ = "finance_bank_boxes"
    __table_args__ = (
        Index(None, "user_id"),
        CheckConstraint("gross >= 0 AND net >= 0 AND deposits > 0", name="amounts_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    bank: Mapped[str] = mapped_column(String(60), server_default="Nubank")
    # % do CDI; nulo = o banco não disse ou é outro indexador.
    cdi_pct: Mapped[Decimal | None] = mapped_column(Numeric(9, 4))
    gross: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    net: Mapped[Decimal] = mapped_column(Numeric(20, 2))  # já sem o imposto
    deposits: Mapped[int] = mapped_column(Integer)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FinanceTransactionRow(_Timestamps, Base):
    """Lançamento de Finanças: saída negativa, na moeda da conta. A descrição (PIX traz
    nome de terceiros) e a observação ficam cifradas com a chave da pessoa.

    `category_source`: `rule` (regra aplicou), `auto` (a que a pessoa sempre usa ali; uma regra
    passa na frente) ou `manual` (a pessoa escolheu; regra nunca troca).
    `transfer_id`: o mesmo nos dois lados de uma transferência (não é gasto nem receita)."""

    __tablename__ = "finance_transactions"
    __table_args__ = (
        # Alvo da FK composta dos comprovantes: anexo só aponta para lançamento da pessoa.
        UniqueConstraint("user_id", "id"),
        UniqueConstraint("account_id", "dedupe_key"),
        Index(None, "user_id", "posted_on"),
        Index(None, "account_id", "posted_on"),
        Index(None, "import_id"),
        Index(
            "ix_finance_transactions__user_id_transfer_id",
            "user_id",
            "transfer_id",
            postgresql_where=text("transfer_id IS NOT NULL"),
        ),
        CheckConstraint("amount <> 0", name="amount_not_zero"),
        CheckConstraint("paid_by_id IS NULL OR amount < 0", name="paid_by_of_expense"),
        Index(
            "ix_finance_transactions__user_id_paid_by_id",
            "user_id",
            "paid_by_id",
            postgresql_where=text("paid_by_id IS NOT NULL"),
        ),
        ForeignKeyConstraint(
            ["user_id", "paid_by_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name="fk_finance_transactions__paid_by",
            ondelete="SET NULL (paid_by_id)",
        ),
        CheckConstraint(
            "(split_purchase_id IS NULL) = (split_payment_id IS NULL) "
            "AND (split_purchase_id IS NULL OR amount > 0)",
            name="split_complete",
        ),
        Index(
            "uq_finance_transactions__user_id_split_purchase_id",
            "user_id",
            "split_purchase_id",
            unique=True,
            postgresql_where=text("split_purchase_id IS NOT NULL"),
        ),
        Index(
            "ix_finance_transactions__user_id_split_payment_id",
            "user_id",
            "split_payment_id",
            postgresql_where=text("split_payment_id IS NOT NULL"),
        ),
        ForeignKeyConstraint(
            ["user_id", "split_purchase_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name="fk_finance_transactions__split_purchase",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "split_payment_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name="fk_finance_transactions__split_payment",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "invoice_month IS NULL OR EXTRACT(DAY FROM invoice_month) = 1",
            name="invoice_month_first_day",
        ),
        CheckConstraint("origin IN ('manual', 'ofx', 'table', 'bank')", name="origin_valid"),
        CheckConstraint(
            "own_share IS NULL OR (amount < 0 AND own_share >= 0 AND own_share < -amount)",
            name="own_share_of_expense",
        ),
        CheckConstraint(
            "reminder_on IS NULL OR reminder IS NOT NULL", name="reminder_day_of_reminder"
        ),
        CheckConstraint(
            "paid_with IS NULL OR paid_with IN "
            "('pix', 'transfer', 'boleto', 'debit', 'cash', 'fee')",
            name="paid_with_valid",
        ),
        CheckConstraint(
            "category_source IS NULL OR category_source IN ('rule', 'manual', 'auto')",
            name="category_source_valid",
        ),
        CheckConstraint(
            "subcategory_id IS NULL OR category_id IS NOT NULL", name="subcategory_needs_category"
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id", "subcategory_id"],
            [
                "finance_subcategories.user_id",
                "finance_subcategories.category_id",
                "finance_subcategories.id",
            ],
            name="fk_finance_transactions__subcategory",
        ),
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
        ),
        ForeignKeyConstraint(
            ["user_id", "import_id"],
            ["finance_imports.user_id", "finance_imports.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID] = mapped_column()
    import_id: Mapped[uuid.UUID | None] = mapped_column()
    posted_on: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    description: Mapped[bytes] = mapped_column(LargeBinary)
    # O nome que a pessoa deu ("Aspirador"); a descrição do banco nunca muda.
    title: Mapped[bytes | None] = mapped_column(LargeBinary)
    note: Mapped[bytes | None] = mapped_column(LargeBinary)
    category_id: Mapped[uuid.UUID | None] = mapped_column()
    category_source: Mapped[str | None] = mapped_column(String(6))
    subcategory_id: Mapped[uuid.UUID | None] = mapped_column()
    # Gasto fixo: nulo = vale o da subcategoria.
    is_fixed: Mapped[bool | None] = mapped_column(Boolean)
    origin: Mapped[str] = mapped_column(String(6))
    # Gasto dividido: a parte da pessoa, positiva; o resto alguém vai devolver.
    own_share: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    # A entrada que a pessoa disse que pagou este gasto (nulo = pela ordem). Não muda total.
    paid_by_id: Mapped[uuid.UUID | None] = mapped_column()
    # Cartão: a pessoa disse que a compra caiu na fatura que vence neste mês (dia 1º). Nulo = a
    # do dia do fechamento.
    invoice_month: Mapped[date | None] = mapped_column(Date)
    # Quando aconteceu de verdade, se não foi no dia do banco. Só informa: não muda total.
    reference_on: Mapped[date | None] = mapped_column(Date)
    # O que a pessoa quer rever depois e, se ela disse, o dia. Só lembra: não muda total.
    reminder: Mapped[bytes | None] = mapped_column(LargeBinary)
    reminder_on: Mapped[date | None] = mapped_column(Date)
    # Quem tem a ver com o lançamento (lista de nomes em JSON, cifrada). Não divide nem cobra.
    related: Mapped[bytes | None] = mapped_column(LargeBinary)
    # A forma de pagamento que a pessoa disse; nulo = a que o texto do banco conta.
    paid_with: Mapped[str | None] = mapped_column(String(8))
    # Só na linha que compensa uma compra separada de um pagamento de fatura: a compra e o
    # pagamento. Sem um dos dois, ela some junto (CASCADE).
    split_purchase_id: Mapped[uuid.UUID | None] = mapped_column()
    split_payment_id: Mapped[uuid.UUID | None] = mapped_column()
    dedupe_key: Mapped[str] = mapped_column(String(64))
    transfer_id: Mapped[uuid.UUID | None] = mapped_column()
    # Etiquetas escolhidas pela pessoa e a marca de "conferi com o banco".
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(24)), server_default="{}")
    reconciled: Mapped[bool] = mapped_column(Boolean, server_default="false")


class FinanceTransactionPartRow(_Timestamps, Base):
    """A parte de um lançamento que é de outra categoria (o vinho da conta do mercado), sem
    sinal. O que não está em parte nenhuma fica na categoria do próprio lançamento."""

    __tablename__ = "finance_transaction_parts"
    __table_args__ = (
        Index(None, "user_id", "transaction_id"),
        CheckConstraint("amount > 0", name="amount_positive"),
        ForeignKeyConstraint(
            ["user_id", "transaction_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name="fk_finance_transaction_parts__transaction",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            name="fk_finance_transaction_parts__category",
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id", "subcategory_id"],
            [
                "finance_subcategories.user_id",
                "finance_subcategories.category_id",
                "finance_subcategories.id",
            ],
            name="fk_finance_transaction_parts__subcategory",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    transaction_id: Mapped[uuid.UUID] = mapped_column()
    category_id: Mapped[uuid.UUID] = mapped_column()
    subcategory_id: Mapped[uuid.UUID | None] = mapped_column()
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))


class FinanceReimbursementRow(_Timestamps, Base):
    """Quanto de uma entrada é a devolução de um gasto. Os lançamentos ficam como vieram do
    banco; os totais descontam este valor dos dois lados. Apagar um deles desfaz a ligação."""

    __tablename__ = "finance_reimbursements"
    __table_args__ = (
        Index(None, "user_id", "expense_id"),
        Index(None, "user_id", "income_id"),
        UniqueConstraint("expense_id", "income_id"),
        CheckConstraint("amount > 0", name="amount_positive"),
        ForeignKeyConstraint(
            ["user_id", "expense_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "income_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expense_id: Mapped[uuid.UUID] = mapped_column()
    income_id: Mapped[uuid.UUID] = mapped_column()
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    # Quem pagou, cifrado. Nulo: a pessoa não disse (ou é de antes desta coluna).
    who: Mapped[bytes | None] = mapped_column(LargeBinary)


class FinanceReceivableRow(_Timestamps, Base):
    """Dinheiro a receber de alguém e o dia de cobrar. `income_id`: a entrada que quitou o
    avulso. Com `expense_id`, o valor é o que falta
    do gasto dividido (derivado), ou a parte desta pessoa nele (`share`, uma linha por pessoa);
    sem ele, é o que a pessoa digitou, em reais. Quem deve e o motivo ficam cifrados."""

    __tablename__ = "finance_receivables"
    __table_args__ = (
        Index(None, "user_id", "expense_id"),
        CheckConstraint(
            "share IS NULL OR (share > 0 AND expense_id IS NOT NULL)", name="share_of_expense"
        ),
        CheckConstraint(
            "(amount IS NULL OR amount > 0) AND NOT (settled_on IS NOT NULL AND given_up_on"
            " IS NOT NULL) AND ((expense_id IS NULL AND amount IS NOT NULL)"
            " OR (expense_id IS NOT NULL AND NOT monthly AND settled_on IS NULL"
            " AND (amount IS NULL) = (given_up_on IS NULL)))",
            name="amount_or_expense",
        ),
        CheckConstraint(
            "income_id IS NULL OR (settled_on IS NOT NULL AND expense_id IS NULL)",
            name="income_of_settled",
        ),
        ForeignKeyConstraint(
            ["user_id", "expense_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "income_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="SET NULL (income_id)",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expense_id: Mapped[uuid.UUID | None] = mapped_column()
    who: Mapped[bytes] = mapped_column(LargeBinary)
    note: Mapped[bytes | None] = mapped_column(LargeBinary)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    # Quanto esta pessoa ainda deve do gasto dividido entre várias; nulo = tudo o que falta.
    share: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    remind_on: Mapped[date] = mapped_column(Date)
    monthly: Mapped[bool] = mapped_column(Boolean, server_default="false")
    settled_on: Mapped[date | None] = mapped_column(Date)
    # A pessoa desistiu de receber. No gasto dividido, `amount` guarda quanto voltou a ser dela.
    given_up_on: Mapped[date | None] = mapped_column(Date)
    details: Mapped[bytes | None] = mapped_column(LargeBinary)  # observações, cifradas
    lent_on: Mapped[date | None] = mapped_column(Date)  # quando o dinheiro saiu (avulso)
    due_on: Mapped[date | None] = mapped_column(Date)  # até quando combinaram de pagar
    income_id: Mapped[uuid.UUID | None] = mapped_column()


class FinancePayableRow(_Timestamps, Base):
    """O que a pessoa deve a alguém que comprou por ela, em reais, e o lançamento que pagou. Quem
    e o motivo ficam cifrados. Apagar o lançamento deixa a dívida como paga, sem ligação."""

    __tablename__ = "finance_payables"
    __table_args__ = (
        Index(None, "user_id", "payment_id"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("payment_id IS NULL OR paid_on IS NOT NULL", name="payment_of_paid"),
        CheckConstraint(
            "method IS NULL OR method IN ('pix', 'cash', 'card', 'transfer', 'other')",
            name="method_valid",
        ),
        ForeignKeyConstraint(
            ["user_id", "payment_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="SET NULL (payment_id)",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    who: Mapped[bytes] = mapped_column(LargeBinary)
    note: Mapped[bytes | None] = mapped_column(LargeBinary)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    bought_on: Mapped[date | None] = mapped_column(Date)
    remind_on: Mapped[date | None] = mapped_column(Date)  # nulo = sem lembrete
    # Como vai pagar ou pagou; só informa.
    method: Mapped[str | None] = mapped_column(String(8))
    paid_on: Mapped[date | None] = mapped_column(Date)
    payment_id: Mapped[uuid.UUID | None] = mapped_column()


class FinanceIncomeCreditRow(_Timestamps, Base):
    """A parte de uma entrada que não é renda nem devolução de um gasto já lançado: o que alguém
    adiantou (crédito, `is_spent` falso) ou o que pagou um avulso (`receivable_id`). Os totais
    descontam este valor da entrada. `purchase_id`: a parcela de uma compra paga inteira; as
    próximas, quando chegam, gastam este crédito. Quem adiantou fica cifrado."""

    __tablename__ = "finance_income_credits"
    __table_args__ = (
        Index(None, "user_id", "income_id"),
        Index(None, "user_id", "purchase_id"),
        Index(None, "receivable_id"),
        CheckConstraint("amount > 0", name="amount_positive"),
        ForeignKeyConstraint(
            ["user_id", "income_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "purchase_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="SET NULL (purchase_id)",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    income_id: Mapped[uuid.UUID] = mapped_column()
    purchase_id: Mapped[uuid.UUID | None] = mapped_column()
    receivable_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("finance_receivables.id", ondelete="SET NULL")
    )
    who: Mapped[bytes] = mapped_column(LargeBinary)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    is_spent: Mapped[bool] = mapped_column(Boolean, server_default="false")


class FinanceBoxUseRow(_Timestamps, Base):
    """Uma compra paga com um resgate da caixinha. Só conta de onde veio o dinheiro: nenhum
    total muda. Apagar um dos lançamentos desfaz a ligação."""

    __tablename__ = "finance_box_uses"
    __table_args__ = (
        UniqueConstraint("expense_id"),
        Index(None, "user_id", "withdrawal_id"),
        Index(None, "user_id", "expense_id"),
        ForeignKeyConstraint(
            ["user_id", "withdrawal_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "expense_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    withdrawal_id: Mapped[uuid.UUID] = mapped_column()
    expense_id: Mapped[uuid.UUID] = mapped_column()


class FinanceBalanceCheckRow(_Timestamps, Base):
    """O saldo que a pessoa viu no banco no dia `checked_on`, um por conta e mês. Se bate com
    o do app é derivado na leitura: mudar um lançamento antigo faz a conferência falhar."""

    __tablename__ = "finance_balance_checks"
    __table_args__ = (
        UniqueConstraint("account_id", "month"),
        Index(None, "user_id", "month"),
        CheckConstraint("EXTRACT(DAY FROM month) = 1", name="month_first_day"),
        CheckConstraint(
            "checked_on >= month AND checked_on < month + interval '1 month'",
            name="checked_in_month",
        ),
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID] = mapped_column()
    month: Mapped[date] = mapped_column(Date)
    checked_on: Mapped[date] = mapped_column(Date)
    balance: Mapped[Decimal] = mapped_column(Numeric(20, 2))


class FinanceInvoiceCheckRow(_Timestamps, Base):
    """O total da fatura que a pessoa viu no banco, um por cartão e mês de vencimento. Se bate
    com o do app é derivado na leitura."""

    __tablename__ = "finance_invoice_checks"
    __table_args__ = (
        UniqueConstraint("account_id", "month"),
        Index(None, "user_id", "month"),
        CheckConstraint("EXTRACT(DAY FROM month) = 1", name="month_first_day"),
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID] = mapped_column()
    month: Mapped[date] = mapped_column(Date)
    total: Mapped[Decimal] = mapped_column(Numeric(20, 2))


class FinanceEntryChangeRow(Base):
    """O que mudou num lançamento: uma linha por campo, escrita por um gatilho do banco (migração
    0107), nunca pelo app. Dos textos cifrados, só que mudaram. Sai com o lançamento."""

    __tablename__ = "finance_entry_changes"
    __table_args__ = (
        Index(None, "user_id", "transaction_id"),
        ForeignKeyConstraint(
            ["user_id", "transaction_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    transaction_id: Mapped[uuid.UUID] = mapped_column()
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    field: Mapped[str] = mapped_column(String(16))
    before: Mapped[str | None] = mapped_column(Text)
    after: Mapped[str | None] = mapped_column(Text)


class FinanceSplitRuleRow(_Timestamps, Base):
    """Divisão de sempre: os gastos novos de uma loja (texto cifrado) ou de um cartão já chegam
    divididos com alguém (nome cifrado). `own_pct`: quanto é da pessoa."""

    __tablename__ = "finance_split_rules"
    __table_args__ = (
        Index(None, "user_id"),
        CheckConstraint("own_pct >= 0 AND own_pct < 100", name="own_pct_range"),
        CheckConstraint("pattern IS NOT NULL OR account_id IS NOT NULL", name="store_or_card"),
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    who: Mapped[bytes] = mapped_column(LargeBinary)
    pattern: Mapped[bytes | None] = mapped_column(LargeBinary)
    account_id: Mapped[uuid.UUID | None] = mapped_column()
    own_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class FinanceClosedMonthRow(_Timestamps, Base):
    """Mês fechado pela pessoa: lançamento à mão não entra, não muda de valor e não sai dele
    até reabrir (apagar a linha)."""

    __tablename__ = "finance_closed_months"
    __table_args__ = (
        UniqueConstraint("user_id", "month"),
        CheckConstraint("EXTRACT(DAY FROM month) = 1", name="month_first_day"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    month: Mapped[date] = mapped_column(Date)


class FinanceAttachmentRow(_Timestamps, Base):
    """Comprovante (PDF ou imagem) de um lançamento de Finanças. O conteúdo fica cifrado
    com a chave da pessoa; o nome do arquivo enviado não é guardado. Apagar o lançamento
    (ou a pessoa) apaga o anexo."""

    __tablename__ = "finance_attachments"
    __table_args__ = (
        Index(None, "user_id"),
        Index(None, "transaction_id"),
        CheckConstraint("kind IN ('pdf', 'png', 'jpeg', 'webp')", name="kind_valid"),
        CheckConstraint("size_bytes BETWEEN 1 AND 2097152", name="size_range"),
        ForeignKeyConstraint(
            ["user_id", "transaction_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    transaction_id: Mapped[uuid.UUID] = mapped_column()
    kind: Mapped[str] = mapped_column(String(4))
    size_bytes: Mapped[int] = mapped_column(Integer)
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class FinanceWarrantyRow(_Timestamps, Base):
    """Garantia de uma compra: o que é, até quando vale e a foto ou o PDF da nota (opcional).
    O nome e o arquivo ficam cifrados; o nome do arquivo enviado não é guardado."""

    __tablename__ = "finance_warranties"
    __table_args__ = (
        Index(None, "user_id"),
        CheckConstraint("ends_on >= bought_on", name="dates_order"),
        CheckConstraint(
            "(kind IS NULL AND size_bytes IS NULL AND content IS NULL)"
            " OR (kind IS NOT NULL AND kind IN ('pdf', 'png', 'jpeg', 'webp')"
            " AND size_bytes IS NOT NULL AND size_bytes BETWEEN 1 AND 2097152"
            " AND content IS NOT NULL)",
            name="file_complete",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[bytes] = mapped_column(LargeBinary)
    bought_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    kind: Mapped[str | None] = mapped_column(String(4))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)


class FinanceBudgetGroupRow(_Timestamps, Base):
    """Grupo do orçamento por % da receita do mês (estilo AUVP), criado pela pessoa: nome e
    %. Apagar o grupo solta as categorias dele; apagar a pessoa apaga."""

    __tablename__ = "finance_budget_groups"
    __table_args__ = (
        UniqueConstraint("user_id", "id"),
        UniqueConstraint("user_id", "name"),
        Index(None, "user_id"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 40", name="name_length"),
        CheckConstraint("percent > 0 AND percent <= 100", name="percent_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(40))
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class FinanceBudgetGroupMemberRow(_Timestamps, Base):
    """Categoria de gasto num grupo do orçamento (no máximo um grupo por categoria).
    Apagar o grupo ou a categoria apaga a ligação."""

    __tablename__ = "finance_budget_group_members"
    __table_args__ = (
        UniqueConstraint("user_id", "category_id"),
        Index(None, "group_id"),
        ForeignKeyConstraint(
            ["user_id", "group_id"],
            ["finance_budget_groups.user_id", "finance_budget_groups.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    group_id: Mapped[uuid.UUID] = mapped_column()
    category_id: Mapped[uuid.UUID] = mapped_column()


class FinanceRecurringRow(_Timestamps, Base):
    """Lançamento recorrente (AUVP): o modelo que se repete a cada `every_months` meses a
    partir de `start_month`, no `day_of_month` (mês curto usa o último dia), até `end_month`
    inclusive (opcional). `amount` com sinal (saída negativa). A descrição é cifrada
    (costuma trazer nomes). Apagar a conta apaga; apagar a categoria leva para a de sobra."""

    __tablename__ = "finance_recurring"
    __table_args__ = (
        # Alvo da FK composta dos meses: o mês só aponta para modelo da pessoa.
        UniqueConstraint("user_id", "id"),
        Index(None, "user_id"),
        CheckConstraint("amount <> 0", name="amount_not_zero"),
        CheckConstraint("day_of_month BETWEEN 1 AND 31", name="day_of_month_range"),
        CheckConstraint("every_months BETWEEN 1 AND 60", name="every_months_range"),
        CheckConstraint("EXTRACT(DAY FROM start_month) = 1", name="start_month_first_day"),
        CheckConstraint(
            "end_month IS NULL OR (EXTRACT(DAY FROM end_month) = 1 AND end_month >= start_month)",
            name="end_month_valid",
        ),
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID] = mapped_column()
    category_id: Mapped[uuid.UUID | None] = mapped_column()
    description: Mapped[bytes] = mapped_column(LargeBinary)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    day_of_month: Mapped[int] = mapped_column(SmallInteger)
    every_months: Mapped[int] = mapped_column(SmallInteger)
    start_month: Mapped[date] = mapped_column(Date)
    end_month: Mapped[date | None] = mapped_column(Date)


class FinanceRecurringMonthRow(_Timestamps, Base):
    """O que a pessoa fez com a ocorrência de um mês de um lançamento recorrente: `posted`
    (virou o lançamento `transaction_id`) ou `skipped` (pulou). Sem linha = em aberto.
    Apagar o lançamento criado reabre a ocorrência; apagar o modelo apaga as linhas."""

    __tablename__ = "finance_recurring_months"
    __table_args__ = (
        UniqueConstraint("user_id", "recurring_id", "month"),
        Index(None, "user_id", "month"),
        # A FK com cascade para o lançamento: apagar lançamentos não varre as marcas.
        Index(None, "transaction_id"),
        CheckConstraint("EXTRACT(DAY FROM month) = 1", name="month_first_day"),
        CheckConstraint("status IN ('posted', 'skipped')", name="status_valid"),
        CheckConstraint(
            "(status = 'posted') = (transaction_id IS NOT NULL)",
            name="status_matches_transaction",
        ),
        ForeignKeyConstraint(
            ["user_id", "recurring_id"],
            ["finance_recurring.user_id", "finance_recurring.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "transaction_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    recurring_id: Mapped[uuid.UUID] = mapped_column()
    month: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(7))
    transaction_id: Mapped[uuid.UUID | None] = mapped_column()


class FinanceBudgetRow(_Timestamps, Base):
    """Orçamento de uma categoria de gasto (Finanças F3), em reais: o padrão de todo mês
    (`month` nulo) ou a exceção de um mês (`month` = dia 1º). Apagar a categoria apaga."""

    __tablename__ = "finance_budgets"
    __table_args__ = (
        Index(None, "user_id"),
        Index(
            "uq_finance_budgets__user_id_category_id_default",
            "user_id",
            "category_id",
            unique=True,
            postgresql_where=text("month IS NULL"),
        ),
        Index(
            "uq_finance_budgets__user_id_category_id_month",
            "user_id",
            "category_id",
            "month",
            unique=True,
            postgresql_where=text("month IS NOT NULL"),
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("month IS NULL OR EXTRACT(DAY FROM month) = 1", name="month_first_day"),
        CheckConstraint(
            "carry_from IS NULL OR (month IS NULL AND EXTRACT(DAY FROM carry_from) = 1)",
            name="carry_from_valid",
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    category_id: Mapped[uuid.UUID] = mapped_column()
    month: Mapped[date | None] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    # Só no padrão: desde que mês a sobra passa para o seguinte (nulo = não passa).
    carry_from: Mapped[date | None] = mapped_column(Date)


class FinanceForecastRow(_Timestamps, Base):
    """Gasto previsto (Finanças F3b), em reais: a cada `every_months` meses a partir de
    `start_month` (nulo = só uma vez), até `end_month` inclusive (opcional). O nome é
    cifrado (costuma trazer nomes: "escola da Ana"). Apagar a categoria leva a previsão
    para a de sobra (como os lançamentos e as regras)."""

    __tablename__ = "finance_forecasts"
    __table_args__ = (
        Index(None, "user_id"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "every_months IS NULL OR every_months BETWEEN 1 AND 60", name="every_months_range"
        ),
        CheckConstraint("EXTRACT(DAY FROM start_month) = 1", name="start_month_first_day"),
        CheckConstraint(
            "end_month IS NULL OR (EXTRACT(DAY FROM end_month) = 1 AND end_month >= start_month)",
            name="end_month_valid",
        ),
        CheckConstraint("saved_amount >= 0", name="saved_not_negative"),
        CheckConstraint(
            "saved_for IS NULL OR EXTRACT(DAY FROM saved_for) = 1", name="saved_for_first_day"
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    category_id: Mapped[uuid.UUID] = mapped_column()
    name: Mapped[bytes] = mapped_column(LargeBinary)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    start_month: Mapped[date] = mapped_column(Date)
    every_months: Mapped[int | None] = mapped_column(SmallInteger)
    end_month: Mapped[date | None] = mapped_column(Date)
    # Cofrinho: o que já está guardado para a ocorrência do mês `saved_for`.
    saved_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2), default=Decimal(0), server_default=text("0")
    )
    saved_for: Mapped[date | None] = mapped_column(Date)


class FinanceLoanRow(_Timestamps, Base):
    """Dívida ou financiamento (ADR 0034), em reais: o contrato e, se a pessoa informar, o saldo
    do banco (`balance`) e o dia dele. O nome é cifrado, como o das previsões."""

    __tablename__ = "finance_loans"
    __table_args__ = (
        Index(None, "user_id"),
        CheckConstraint("method IN ('price', 'sac')", name="method_valid"),
        CheckConstraint("rate_period IN ('month', 'year')", name="rate_period_valid"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("rate_pct BETWEEN 0 AND 1000", name="rate_pct_range"),
        CheckConstraint("months BETWEEN 1 AND 480", name="months_range"),
        CheckConstraint(
            "(balance IS NULL) = (balance_on IS NULL) AND (balance IS NULL OR balance > 0)",
            name="balance_with_date",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[bytes] = mapped_column(LargeBinary)
    method: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    rate_pct: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    rate_period: Mapped[str] = mapped_column(String(10))
    months: Mapped[int] = mapped_column(SmallInteger)
    first_due: Mapped[date] = mapped_column(Date)
    balance: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    balance_on: Mapped[date | None] = mapped_column(Date)


class FinanceRewardRow(_Timestamps, Base):
    """Programa de pontos, milhas ou cashback: o saldo, o que vence e, num ano, quanto o cartão
    devolveu em reais e quanto custou de anuidade. Tudo digitado; o nome é cifrado."""

    __tablename__ = "finance_rewards"
    __table_args__ = (
        Index(None, "user_id"),
        CheckConstraint("kind IN ('points', 'miles', 'cashback')", name="kind_valid"),
        CheckConstraint("balance >= 0", name="balance_not_negative"),
        CheckConstraint(
            "(expiring IS NULL) = (expires_on IS NULL)"
            " AND (expiring IS NULL OR (expiring > 0 AND expiring <= balance))",
            name="expiring_with_date",
        ),
        CheckConstraint(
            "(result_year IS NULL) = (returned IS NULL) AND (returned IS NULL) = (fee IS NULL)"
            " AND (returned IS NULL OR (returned >= 0 AND fee >= 0))",
            name="result_complete",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[bytes] = mapped_column(LargeBinary)
    kind: Mapped[str] = mapped_column(String(10))
    balance: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    expiring: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    expires_on: Mapped[date | None] = mapped_column(Date)
    result_year: Mapped[int | None] = mapped_column(SmallInteger)
    returned: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    fee: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))


class FinanceRuleRow(_Timestamps, Base):
    """Regra: "descrição contém o texto" (cifrado: costuma trazer nomes), opcionalmente numa
    conta e numa faixa de valor absoluto. Dá a categoria e, se a pessoa quiser, a subcategoria,
    o nome (cifrado), as etiquetas e a marca de conferido."""

    __tablename__ = "finance_rules"
    __table_args__ = (
        Index(None, "user_id"),
        CheckConstraint(
            "min_amount IS NULL OR max_amount IS NULL OR min_amount <= max_amount",
            name="range_valid",
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
        ),
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id", "subcategory_id"],
            [
                "finance_subcategories.user_id",
                "finance_subcategories.category_id",
                "finance_subcategories.id",
            ],
            name="fk_finance_rules__subcategory",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    pattern: Mapped[bytes] = mapped_column(LargeBinary)
    title: Mapped[bytes | None] = mapped_column(LargeBinary)
    subcategory_id: Mapped[uuid.UUID | None] = mapped_column()
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(24)), server_default="{}")
    reconciled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    category_id: Mapped[uuid.UUID] = mapped_column()
    account_id: Mapped[uuid.UUID | None] = mapped_column()
    min_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    max_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))


class AuditEventRow(_Timestamps, Base):
    """O que mudou na conta e quando (sem valores). Apagar a conta apaga junto."""

    __tablename__ = "audit_events"
    __table_args__ = (Index(None, "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    action: Mapped[str] = mapped_column(String(48))
    detail: Mapped[str] = mapped_column(String(200))


class CorporateEventRow(_Timestamps, Base):
    """Desdobro, grupamento, bonificação, subscrição ou amortização (extrato ou à mão).

    Na amortização, `unit_cost` é a devolução de capital por cota: sempre informada.

    `unit_cost` nulo em bonificação/subscrição = custo pendente (a B3 não informa);
    a pessoa pode completar mesmo em evento importado.

    `typed_quantity`: a pessoa lançou o evento à mão e esta importação o confirmou; é a
    quantidade que ela tinha lançado, para desfazer a importação devolver (ADR 0031).
    """

    __tablename__ = "corporate_events"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "dedupe_key"),
        Index(None, "user_id", "portfolio_id", "event_date"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        # A importação é da mesma carteira (desfazer nunca apaga linha de outra).
        ForeignKeyConstraint(
            ["portfolio_id", "import_id"],
            ["imports.portfolio_id", "imports.id"],
            ondelete="CASCADE",
        ),
        Index(None, "import_id"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="unit_cost_not_negative"),
        CheckConstraint(
            "unit_cost IS NULL OR kind IN ('bonus', 'subscription', 'amortization')",
            name="unit_cost_kind",
        ),
        CheckConstraint(
            "kind <> 'amortization' OR (unit_cost IS NOT NULL AND unit_cost > 0"
            " AND currency = 'BRL')",
            name="amortization_value",
        ),
        CheckConstraint(f"kind IN {_EVENT_KINDS}", name="kind_valid"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint(
            "typed_quantity IS NULL OR (typed_quantity > 0 AND import_id IS NOT NULL)",
            name="typed_quantity_confirmed",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Carteira dona da linha (FK composta: sempre uma carteira da mesma pessoa).
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    import_id: Mapped[uuid.UUID | None] = mapped_column()
    event_date: Mapped[date] = mapped_column(Date)
    ticker: Mapped[str] = mapped_column(String(12))
    # Código com que a linha entrou, quando o de hoje é outro (troca de código, ADR 0013).
    ticker_before: Mapped[str | None] = mapped_column(String(12))
    kind: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    currency: Mapped[str] = mapped_column(String(3))
    dedupe_key: Mapped[str] = mapped_column(String(64))
    typed_quantity: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))


class HoldingRow(_Timestamps, Base):
    """Investimento acompanhado pelo valor (renda fixa, Tesouro, fundos, cripto, conta).

    `source_ref` = SHA-256 do produto da B3 quando foi criado por uma importação (um
    investimento por produto); nulo quando cadastrado à mão.
    """

    __tablename__ = "holdings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "custom_class_id"],
            ["user_custom_classes.user_id", "user_custom_classes.id"],
            ondelete="SET NULL (custom_class_id)",
        ),
        Index(None, "user_id", "portfolio_id"),
        UniqueConstraint("portfolio_id", "source_ref"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        UniqueConstraint("user_id", "id"),
        # Alvo da FK composta dos movimentos: movimento só aponta para investimento da
        # mesma carteira (defesa em profundidade, além do filtro nos repositórios).
        UniqueConstraint("portfolio_id", "id"),
        CheckConstraint(f"asset_class IN {_ASSET_CLASSES}", name="asset_class_valid"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        # Indexador e título do Tesouro (ADR 0020): opcionais, sempre em par.
        CheckConstraint(f"index_kind IN {_INDEX_KINDS}", name="index_kind_valid"),
        CheckConstraint("(index_kind IS NULL) = (index_rate IS NULL)", name="index_pair"),
        CheckConstraint(
            "index_rate IS NULL OR (index_rate >= 0 AND index_rate <= 300)",
            name="index_rate_range",
        ),
        CheckConstraint(f"treasury_bond IN {_TREASURY_BONDS}", name="treasury_bond_valid"),
        CheckConstraint(
            "(treasury_bond IS NULL) = (treasury_quantity IS NULL)", name="treasury_pair"
        ),
        CheckConstraint(
            "treasury_quantity IS NULL OR treasury_quantity > 0",
            name="treasury_quantity_positive",
        ),
        CheckConstraint(
            "treasury_bond IS NULL OR maturity_date IS NOT NULL", name="treasury_needs_maturity"
        ),
        # Tributação para o líquido estimado (caso rf-001): opcional.
        CheckConstraint(f"tax_regime IN {_TAX_REGIMES}", name="tax_regime_valid"),
        CheckConstraint(
            "tax_regime IS NULL OR (currency = 'BRL' AND asset_class IN ('renda_fixa', 'tesouro'))",
            name="tax_regime_fixed_income",
        ),
        # Previdência privada (caso previdencia-001): um fundo em reais, com o plano.
        CheckConstraint("pension_plan IN ('pgbl', 'vgbl')", name="pension_plan_valid"),
        CheckConstraint(
            "pension_regime IN ('progressive', 'regressive')", name="pension_regime_valid"
        ),
        CheckConstraint(
            "pension_regime IS NULL OR pension_plan IS NOT NULL", name="pension_regime_needs_plan"
        ),
        CheckConstraint(
            "pension_plan IS NULL OR (currency = 'BRL' AND asset_class = 'fundos')",
            name="pension_is_fund",
        ),
        # Cota diária da CVM: o CNPJ do fundo e quantas cotas, sempre em par.
        CheckConstraint("fund_cnpj ~ '^[0-9A-Z]{12}[0-9]{2}$'", name="fund_cnpj_valid"),
        CheckConstraint("(fund_cnpj IS NULL) = (fund_quotas IS NULL)", name="fund_pair"),
        CheckConstraint("fund_quotas IS NULL OR fund_quotas > 0", name="fund_quotas_positive"),
        CheckConstraint(
            "fund_cnpj IS NULL OR (currency = 'BRL' AND asset_class = 'fundos')",
            name="fund_is_fund",
        ),
        # Caixinha (ADR 0053): renda fixa em reais, com nome e descrição da pessoa.
        CheckConstraint(
            "NOT is_box OR (currency = 'BRL' AND asset_class = 'renda_fixa')",
            name="box_is_fixed_income",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Carteira dona da linha (FK composta: sempre uma carteira da mesma pessoa).
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    name: Mapped[str] = mapped_column(String(80))
    asset_class: Mapped[str] = mapped_column(String(24))
    currency: Mapped[str] = mapped_column(String(3))
    institution: Mapped[str | None] = mapped_column(String(80))
    is_emergency_reserve: Mapped[bool] = mapped_column(Boolean, server_default="false")
    maturity_date: Mapped[date | None] = mapped_column(Date)
    # Texto curto combinado na aplicação ("110% do CDI"); o app não calcula com ele.
    rate_label: Mapped[str | None] = mapped_column(String(40))
    # Indexador estruturado para a projeção bruta (prefixed: % a.a.; cdi: % do CDI;
    # ipca: IPCA + % a.a.).
    index_kind: Mapped[str | None] = mapped_column(String(16))
    index_rate: Mapped[Decimal | None] = mapped_column(Numeric(9, 4))
    # Título do Tesouro Direto (o vencimento é `maturity_date`) e quantidade de títulos:
    # valor de hoje = PU de resgate público x quantidade, com o opt-in de cotações.
    treasury_bond: Mapped[str | None] = mapped_column(String(24))
    treasury_quantity: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))
    # Tributação (regressive, exempt, flat) para o líquido estimado na curva (caso rf-001).
    tax_regime: Mapped[str | None] = mapped_column(String(16))
    # PGBL ou VGBL e como o resgate é tributado (nulo = ainda não escolheu).
    pension_plan: Mapped[str | None] = mapped_column(String(8))
    pension_regime: Mapped[str | None] = mapped_column(String(16))
    fund_cnpj: Mapped[str | None] = mapped_column(String(14))
    fund_quotas: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))
    is_box: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    # Para que é o dinheiro ("viagem de julho"); como o nome, recusa número de conta.
    description: Mapped[str | None] = mapped_column(String(300))
    # Classe criada pela pessoa; `asset_class` guarda a base dela.
    custom_class_id: Mapped[uuid.UUID | None] = mapped_column()
    source_ref: Mapped[str | None] = mapped_column(String(64))


class HoldingEntryRow(_Timestamps, Base):
    """Aporte, resgate ou saldo informado de um investimento (moeda = a do investimento)."""

    __tablename__ = "holding_entries"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "dedupe_key"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["portfolio_id", "holding_id"],
            ["holdings.portfolio_id", "holdings.id"],
            ondelete="CASCADE",
        ),
        # A importação é da mesma carteira (desfazer nunca apaga linha de outra).
        ForeignKeyConstraint(
            ["portfolio_id", "import_id"],
            ["imports.portfolio_id", "imports.id"],
            ondelete="CASCADE",
        ),
        Index(None, "holding_id", "entry_date"),
        Index(None, "user_id", "portfolio_id"),
        Index(None, "import_id"),
        CheckConstraint(f"kind IN {_HOLDING_ENTRY_KINDS}", name="kind_valid"),
        CheckConstraint("amount >= 0", name="amount_not_negative"),
        CheckConstraint("kind IN ('balance', 'close') OR amount > 0", name="flow_positive"),
        CheckConstraint("kind <> 'close' OR amount = 0", name="close_without_amount"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Carteira dona da linha (FK composta: sempre uma carteira da mesma pessoa).
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    holding_id: Mapped[uuid.UUID] = mapped_column()
    import_id: Mapped[uuid.UUID | None] = mapped_column()
    entry_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(16))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    dedupe_key: Mapped[str] = mapped_column(String(64))


class SubscriptionRightRow(_Timestamps, Base):
    """Movimento de direito ou recibo de subscrição lido do extrato (ADR 0030). Fica fora
    do ledger: só alimenta a visão da posição de direitos; nada de preço médio ou IR."""

    __tablename__ = "subscription_rights"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "dedupe_key"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        # A importação é da mesma carteira: desfazê-la apaga só os movimentos dela.
        ForeignKeyConstraint(
            ["portfolio_id", "import_id"],
            ["imports.portfolio_id", "imports.id"],
            ondelete="CASCADE",
        ),
        Index(None, "user_id", "portfolio_id", "move_date"),
        Index(None, "import_id"),
        CheckConstraint(f"kind IN {_RIGHTS_MOVE_KINDS}", name="kind_valid"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price IS NULL OR unit_price > 0", name="unit_price_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    import_id: Mapped[uuid.UUID] = mapped_column()
    move_date: Mapped[date] = mapped_column(Date)
    ticker: Mapped[str] = mapped_column(String(12))
    kind: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    dedupe_key: Mapped[str] = mapped_column(String(64))


class LoanExitRow(_Timestamps, Base):
    """Ações que saíram sem preço no extrato (empréstimo) e não voltaram no mesmo arquivo.
    Fora do ledger: só serve para perguntar se uma compra igual depois é a volta."""

    __tablename__ = "loan_exits"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "dedupe_key"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["portfolio_id", "import_id"],
            ["imports.portfolio_id", "imports.id"],
            ondelete="CASCADE",
        ),
        Index(None, "user_id", "portfolio_id"),
        Index(None, "import_id"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID] = mapped_column()
    import_id: Mapped[uuid.UUID] = mapped_column()
    exit_date: Mapped[date] = mapped_column(Date)
    ticker: Mapped[str] = mapped_column(String(12))
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    dedupe_key: Mapped[str] = mapped_column(String(64))


class ReserveGoalRow(_Timestamps, Base):
    """Meta da reserva de emergência: custo mensal x meses, por moeda."""

    __tablename__ = "reserve_goals"
    __table_args__ = (
        CheckConstraint("monthly_cost > 0", name="monthly_cost_positive"),
        CheckConstraint("months BETWEEN 1 AND 120", name="months_range"),
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    monthly_cost: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    months: Mapped[int] = mapped_column(Integer)


class FinancialGoalRow(_Timestamps, Base):
    """Meta salva da pessoa, em reais: patrimônio líquido ou renda passiva por mês, com
    mês-alvo opcional. Uma por tipo."""

    __tablename__ = "financial_goals"
    __table_args__ = (
        CheckConstraint("kind IN ('net_worth', 'passive_income')", name="kind_valid"),
        CheckConstraint("target > 0", name="target_positive"),
        CheckConstraint(
            "target_month IS NULL OR EXTRACT(DAY FROM target_month) = 1",
            name="target_month_first_day",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    target: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    target_month: Mapped[date | None] = mapped_column(Date)


class ObjectiveRow(_Timestamps, Base):
    """Objetivo com nome da pessoa, em reais (viagem, carro, entrada): quanto quer, quanto
    já guardou (ou o saldo da conta ligada) e o mês-alvo opcional."""

    __tablename__ = "objectives"
    __table_args__ = (
        Index(None, "user_id"),
        # Conta da mesma pessoa; apagar a conta só desfaz a ligação.
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            ondelete="SET NULL (account_id)",
        ),
        ForeignKeyConstraint(
            ["user_id", "holding_id"],
            ["holdings.user_id", "holdings.id"],
            ondelete="SET NULL (holding_id)",
        ),
        CheckConstraint("account_id IS NULL OR holding_id IS NULL", name="one_source"),
        CheckConstraint("target > 0", name="target_positive"),
        CheckConstraint("saved >= 0", name="saved_not_negative"),
        CheckConstraint(
            "target_month IS NULL OR EXTRACT(DAY FROM target_month) = 1",
            name="target_month_first_day",
        ),
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            ondelete="SET NULL (category_id)",
        ),
        CheckConstraint(
            "follows IS NULL OR follows IN ('asset', 'fixed_income', 'spending')",
            name="follows_valid",
        ),
        CheckConstraint(
            "follows IS NULL OR (account_id IS NULL AND holding_id IS NULL)", name="one_origin"
        ),
        CheckConstraint(
            "(ticker IS NOT NULL) = (COALESCE(follows, '') = 'asset')", name="ticker_of_asset"
        ),
        CheckConstraint(
            "category_id IS NULL OR COALESCE(follows, '') = 'spending'", name="category_of_spending"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    target: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    saved: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    target_month: Mapped[date | None] = mapped_column(Date)
    account_id: Mapped[uuid.UUID | None] = mapped_column()
    holding_id: Mapped[uuid.UUID | None] = mapped_column()  # a caixinha que o objetivo acompanha
    # O número do app que a meta segue: o valor de um ativo, a renda fixa e outros, ou o gasto
    # médio de uma categoria (aí o alvo é um limite). Nulo = guardado, conta ou caixinha.
    follows: Mapped[str | None] = mapped_column(String(12))
    ticker: Mapped[str | None] = mapped_column(String(12))
    # Apagar a categoria deixa a meta sem ela, para a pessoa escolher outra.
    category_id: Mapped[uuid.UUID | None] = mapped_column()


class SimulatorScenarioRow(_Timestamps, Base):
    """Cenário guardado do simulador: as premissas digitadas, nunca o resultado. `inputs` é o
    `Inputs` de `routes/simulator_scenarios.py`, com os valores em reais como texto exato."""

    __tablename__ = "simulator_scenarios"
    __table_args__ = (Index(None, "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    inputs: Mapped[dict[str, object]] = mapped_column(JSONB)


class IndexRateRow(_Timestamps, Base):
    """Taxa diária de um índice público (CDI e Selic). Referência global: sem `user_id`.

    Só dias já publicados; dado fechado não é buscado de novo (regra pipelines.md).
    """

    __tablename__ = "index_rates"
    __table_args__ = (
        CheckConstraint(f"series IN {_INDEX_SERIES}", name="series_valid"),
        CheckConstraint("rate >= 0 AND rate < 1", name="rate_range"),
    )

    series: Mapped[str] = mapped_column(String(16), primary_key=True)
    rate_date: Mapped[date] = mapped_column(Date, primary_key=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 8))  # % ao dia


class PriceHistoryRow(_Timestamps, Base):
    """Fechamento diário público de um ativo, no preço da época (sem o ajuste de
    desdobramento). Referência global: sem `user_id` e sem nada de quem tem o ativo
    (ADR 0006). Só dias passados; dado fechado não é buscado de novo.
    """

    __tablename__ = "price_history"
    __table_args__ = (
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint("close > 0", name="close_positive"),
    )

    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    price_date: Mapped[date] = mapped_column(Date, primary_key=True)
    close: Mapped[Decimal] = mapped_column(Numeric(20, 8))


class PriceCoverageRow(_Timestamps, Base):
    """Intervalo de dias já pedido ao provedor para um ativo (com ou sem pregão), para
    um buraco não ser pedido de novo. Referência global, sem `user_id`."""

    __tablename__ = "price_coverage"
    __table_args__ = (
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint("covered_from <= covered_until", name="range_valid"),
    )

    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    covered_from: Mapped[date] = mapped_column(Date)
    covered_until: Mapped[date] = mapped_column(Date)


class WatchlistItemRow(_Timestamps, Base):
    """Ativo que a pessoa quer acompanhar (comprar no futuro, ver se compensa), com
    preço teto opcional e uma nota curta. Não precisa ter sido negociado."""

    __tablename__ = "watchlist_items"
    __table_args__ = (
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint(
            "ceiling_price IS NULL OR ceiling_price > 0", name="ceiling_price_positive"
        ),
        CheckConstraint(
            "max_price_to_book IS NULL OR max_price_to_book > 0",
            name="max_price_to_book_positive",
        ),
        CheckConstraint("priority IS NULL OR priority BETWEEN 1 AND 5", name="priority_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    currency: Mapped[str] = mapped_column(String(3))
    ceiling_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    # P/VP máximo: abaixo dele, a pessoa é avisada.
    max_price_to_book: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    # Quanto a pessoa quer comprar: 5 é o que mais quer. Só ordena a lista.
    priority: Mapped[int | None] = mapped_column(SmallInteger)
    # Texto livre (P2): o servidor recusa número de conta, agência e CPF.
    note: Mapped[str | None] = mapped_column(String(120))


class PriceAlertRow(_Timestamps, Base):
    """Avisar quando o preço de um ativo subir (`up`) ou cair (`down`) até um valor (ADR 0062)."""

    __tablename__ = "price_alerts"
    __table_args__ = (
        CheckConstraint(f"currency IN {_CURRENCIES}", name="currency_valid"),
        CheckConstraint("direction IN ('up', 'down')", name="direction_valid"),
        CheckConstraint("price > 0", name="price_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    ticker: Mapped[str] = mapped_column(String(12))
    currency: Mapped[str] = mapped_column(String(3))
    direction: Mapped[str] = mapped_column(String(4))
    price: Mapped[Decimal] = mapped_column(Numeric(20, 8))


class NoticeMarkRow(_Timestamps, Base):
    """O que a pessoa fez com um comunicado (ADR 0060). Guarda o título e o link, para o
    histórico continuar depois que ele sai do arquivo da CVM. Comunicado sem linha é novo."""

    __tablename__ = "notice_marks"
    __table_args__ = (
        CheckConstraint("status IN ('seen', 'later', 'skipped')", name="status_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Número do documento na origem (público).
    key: Mapped[str] = mapped_column(String(90), primary_key=True)
    code: Mapped[str] = mapped_column(String(4))
    status: Mapped[str] = mapped_column(String(8))
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(400))
    day: Mapped[date] = mapped_column(Date)
    event_day: Mapped[date | None] = mapped_column(Date)


class BasketPriceRow(_Timestamps, Base):
    """Preço de um produto da cesta fixa da pessoa num dia, e quanto ela compra por mês."""

    __tablename__ = "basket_prices"
    __table_args__ = (
        UniqueConstraint("user_id", "item", "on_date"),
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    item: Mapped[str] = mapped_column(String(60))
    on_date: Mapped[date] = mapped_column(Date)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    quantity: Mapped[Decimal] = mapped_column(Numeric(8, 3))


class ConcentrationLimitRow(_Timestamps, Base):
    """Limite de concentração da pessoa (% da carteira), por ativo e por classe.

    Acima dele o ativo ou a classe é apontado; o plano de aporte também avisa. Sem linha
    ou com campo vazio, nada é apontado.
    """

    __tablename__ = "concentration_limits"
    __table_args__ = (
        CheckConstraint("asset_pct IS NULL OR asset_pct BETWEEN 1 AND 100", name="asset_pct_range"),
        CheckConstraint("class_pct IS NULL OR class_pct BETWEEN 1 AND 100", name="class_pct_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    asset_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    class_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


class RebalanceReminderRow(_Timestamps, Base):
    """Lembrete de rebalancear: distância da meta da classe, em pontos percentuais, e de
    quantos em quantos meses revisar, contados da última revisão. Campo vazio = sem aviso."""

    __tablename__ = "rebalance_reminders"
    __table_args__ = (
        CheckConstraint(
            "distance_points IS NULL OR distance_points BETWEEN 1 AND 50",
            name="distance_points_range",
        ),
        CheckConstraint(
            "every_months IS NULL OR every_months BETWEEN 1 AND 24", name="every_months_range"
        ),
        CheckConstraint(
            "every_months IS NULL OR reviewed_on IS NOT NULL", name="interval_has_start"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    distance_points: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    every_months: Mapped[int | None] = mapped_column(SmallInteger)
    reviewed_on: Mapped[date | None] = mapped_column(Date)


class TaxOpeningLossRow(_Timestamps, Base):
    """Prejuízo a compensar de antes do primeiro lançamento, por grupo de compensação
    (operações comuns ou FII), informado pela pessoa. O saldo dos meses seguintes é
    sempre recalculado do ledger; só este ponto de partida é guardado."""

    __tablename__ = "tax_opening_losses"
    __table_args__ = (
        CheckConstraint("pool IN ('comum', 'fii')", name="pool_valid"),
        CheckConstraint("amount >= 0", name="amount_not_negative"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    pool: Mapped[str] = mapped_column(String(8), primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))


class DarfPaymentRow(_Timestamps, Base):
    """Pagamento de um DARF informado pela pessoa (data e valores da guia paga).

    O imposto do mês continua recalculado do ledger (ADR 0007); só o fato de ter pago é
    guardado. Por pessoa (o DARF é do CPF), não por carteira. Multa e juros são os da
    guia, nunca calculados aqui.
    """

    __tablename__ = "darf_payments"
    __table_args__ = (
        UniqueConstraint("user_id", "period"),
        CheckConstraint("EXTRACT(DAY FROM period) = 1", name="period_first_day"),
        CheckConstraint("paid_on >= period", name="paid_after_period_start"),
        CheckConstraint("principal > 0", name="principal_positive"),
        CheckConstraint("fine >= 0", name="fine_not_negative"),
        CheckConstraint("interest >= 0", name="interest_not_negative"),
        CheckConstraint("currency = 'BRL'", name="currency_brl"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Mês de apuração (primeiro dia do mês).
    period: Mapped[date] = mapped_column(Date)
    paid_on: Mapped[date] = mapped_column(Date)
    principal: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    fine: Mapped[Decimal] = mapped_column(Numeric(20, 2), server_default="0")
    interest: Mapped[Decimal] = mapped_column(Numeric(20, 2), server_default="0")
    currency: Mapped[str] = mapped_column(String(3), server_default="BRL")


class KeyCheckRow(_Timestamps, Base):
    """Impressão de uma chave do servidor (desde a 0040): o HMAC de um texto fixo com a
    chave daquela finalidade (hoje só `hash-key`, a `APP_HASH_KEY`). Nunca guarda a chave;
    serve para os comandos do administrador notarem uma chave errada antes de os HMACs
    deixarem de bater. Não pertence a ninguém."""

    __tablename__ = "key_checks"

    purpose: Mapped[str] = mapped_column(String(40), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))


class DeletedItemRow(_Timestamps, Base):
    """Lixeira: o que a pessoa apagou, por 30 dias (`created_at` = quando apagou). `rows` são
    as linhas como estavam nas tabelas; o que lá é cifrado continua cifrado aqui."""

    __tablename__ = "deleted_items"
    __table_args__ = (
        Index(None, "user_id", "created_at"),
        CheckConstraint("kind IN ('trade', 'income', 'holding', 'transaction')", name="kind_valid"),
        ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    portfolio_id: Mapped[uuid.UUID | None] = mapped_column()  # nulo em Finanças
    kind: Mapped[str] = mapped_column(String(12))
    rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)


class FinanceTagLimitRow(_Timestamps, Base):
    """Teto de uma etiqueta (viagem, obra), com começo e fim opcionais."""

    __tablename__ = "finance_tag_limits"
    __table_args__ = (
        UniqueConstraint("user_id", "tag"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "starts_on IS NULL OR ends_on IS NULL OR starts_on <= ends_on", name="dates_in_order"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    tag: Mapped[str] = mapped_column(String(24))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)


class FgtsBalanceRow(_Timestamps, Base):
    """Saldo do FGTS informado num dia, por empregador. Fica fora do patrimônio."""

    __tablename__ = "fgts_balances"
    __table_args__ = (
        UniqueConstraint("user_id", "employer", "on_date"),
        CheckConstraint("balance >= 0", name="balance_not_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    employer: Mapped[str] = mapped_column(String(60))
    on_date: Mapped[date] = mapped_column(Date)
    balance: Mapped[Decimal] = mapped_column(Numeric(20, 2))
