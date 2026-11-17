"""Casos de uso do ledger persistido: importar arquivo, listar, desfazer e ler a carteira.

Idempotência (regra pipelines.md):
- arquivo idêntico (mesmo SHA-256) para o mesmo usuário → "já importado", nada muda;
- cada lançamento ou provento tem `dedupe_key` determinística (ver `dedupe.py`);
  reenviar períodos sobrepostos só insere o que é novo.
- Limitação: o mesmo negócio vindo de fontes diferentes (Excel da B3 sem custos e
  CSV com custos) gera chaves diferentes; não misture as duas fontes para o mesmo
  período até existir a conciliação.

Dois tipos de arquivo:
- negociações (modelo CSV, Excel de Negociação da B3): toda importação ou exclusão
  revalida o ledger inteiro com `build_portfolio`; se ficar inconsistente (venda maior
  que a posição, day trade), o erro sobe e a transação inteira é desfeita;
- proventos (Excel de Movimentação da B3): não mexem nas posições.

Toda importação e exclusão fica na auditoria (nome do arquivo e contagem, sem valores).
"""

import hashlib
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.connectors.base import ParseError, ParseResult
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.application.dedupe import income_fields, keys_in_order, trade_fields
from carteira.application.portfolio_preview import PortfolioPreview, parse_file
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import Trade
from carteira.domain.portfolio.position import build_portfolio

INCOME_SOURCES = frozenset({"b3_movimentacao"})


class EmptyImportError(DomainError):
    """Arquivo sem nenhum lançamento válido."""


class ImportNotFoundError(DomainError):
    """Importação inexistente ou de outro usuário."""


class ImportInUseError(DomainError):
    """Desfazer a importação deixaria o ledger inconsistente."""


class ValueOutOfRangeError(DomainError):
    """Valor que não cabe nas colunas do banco."""


class AccountLimitError(DomainError):
    """A conta passaria do limite de lançamentos ou proventos."""


# Limites das colunas NUMERIC (ver models.py): parte inteira de cada uma.
_MAX_QUANTITY = Decimal(10) ** 18
_MAX_UNIT_PRICE = Decimal(10) ** 12
_MAX_MONEY = Decimal(10) ** 18
_CENT = Decimal("0.01")
# Casas decimais das colunas (NUMERIC(28,10), (20,8) e (20,2)): mais casas seriam
# arredondadas em silêncio pelo banco (ou viram 0 e quebram o CHECK > 0).
_QUANTITY_PLACES = Decimal("1e-10")
_PRICE_PLACES = Decimal("1e-8")
# Teto por conta: uso pessoal/familiar; protege a API de listas e cálculos gigantes.
MAX_TRADES_PER_USER = 50_000
MAX_INCOME_PER_USER = 50_000


@dataclass(frozen=True, slots=True)
class ImportResult:
    import_id: uuid.UUID
    source: str
    kind: str  # "trades" ou "income"
    file_name: str
    trades_read: int
    inserted: int
    duplicates: int
    already_imported: bool
    errors: tuple[ParseError, ...]


def dedupe_keys(trades: Sequence[Trade]) -> list[str]:
    return keys_in_order(trade_fields(trade) for trade in trades)


def income_dedupe_keys(events: Sequence[IncomeEvent]) -> list[str]:
    return keys_in_order(income_fields(event) for event in events)


def clean_file_name(raw: str) -> str:
    cleaned = "".join(c for c in raw if not unicodedata.category(c).startswith("C"))
    return cleaned.strip()[-255:] or "arquivo"


def check_trade_ranges(trades: Sequence[Trade]) -> None:
    for trade in trades:
        if (
            trade.quantity >= _MAX_QUANTITY
            or trade.unit_price.amount >= _MAX_UNIT_PRICE
            or trade.fees.amount >= _MAX_MONEY
        ):
            raise ValueOutOfRangeError("Valores fora do intervalo aceito.")
        if (
            trade.quantity != trade.quantity.quantize(_QUANTITY_PLACES)
            or trade.unit_price.amount != trade.unit_price.amount.quantize(_PRICE_PLACES)
            or trade.fees.amount != trade.fees.amount.quantize(_CENT)
        ):
            raise ValueOutOfRangeError(
                "Casas decimais demais (quantidade até 10, preço até 8, custos até 2)."
            )


def check_income_ranges(events: Sequence[IncomeEvent]) -> None:
    for event in events:
        if event.amount.amount >= _MAX_MONEY or (
            event.quantity is not None and event.quantity >= _MAX_QUANTITY
        ):
            raise ValueOutOfRangeError("Valores fora do intervalo aceito.")
        if event.amount.amount != event.amount.amount.quantize(_CENT):
            raise ValueOutOfRangeError("Valores de proventos devem ter até 2 casas decimais.")


def require_room(current: int, adding: int, limit: int) -> None:
    """Recusa a mudança se a conta passaria do limite (conta pelo pior caso)."""
    if current + adding > limit:
        raise AccountLimitError(f"Limite de {limit:,} itens por conta atingido.".replace(",", "."))


def import_file(
    repo: LedgerRepository,
    income_repo: IncomeRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    *,
    file_name: str,
    content: bytes,
) -> ImportResult:
    source, parsed = parse_file(file_name, content)
    if source in INCOME_SOURCES:
        return _import_income(repo, income_repo, audit, user_id, file_name, content, source, parsed)
    if not parsed.trades:
        first = parsed.errors[0].message if parsed.errors else "Arquivo vazio."
        raise EmptyImportError(f"Nenhum lançamento válido no arquivo. {first}")
    check_trade_ranges(parsed.trades)
    file_hash = hashlib.sha256(content).hexdigest()
    safe_name = clean_file_name(file_name)

    repo.lock_user(user_id)
    existing = repo.find_import_by_hash(user_id, file_hash)
    if existing is not None:
        return _already_imported(existing.id, existing.file_name, source, "trades", parsed)

    require_room(repo.count_trades(user_id), len(parsed.trades), MAX_TRADES_PER_USER)
    keys = dedupe_keys(parsed.trades)
    known = repo.existing_keys(user_id, keys)
    new = [(trade, key) for trade, key in zip(parsed.trades, keys, strict=True) if key not in known]
    row = repo.add_import(
        user_id=user_id,
        source=source,
        file_name=safe_name,
        file_sha256=file_hash,
        trades_read=len(parsed.trades),
        trades_inserted=0,
    )
    inserted = repo.add_trades(user_id, row.id, new)
    row.trades_inserted = inserted
    build_portfolio(repo.list_trades(user_id))  # valida o ledger inteiro; erro desfaz tudo
    audit.record(user_id, "import.created", f"{safe_name}: {inserted} lançamento(s) novo(s)")
    return ImportResult(
        import_id=row.id,
        source=source,
        kind="trades",
        file_name=safe_name,
        trades_read=len(parsed.trades),
        inserted=inserted,
        duplicates=len(parsed.trades) - inserted,
        already_imported=False,
        errors=tuple(parsed.errors),
    )


def _import_income(  # noqa: PLR0917 - etapa interna de import_file
    repo: LedgerRepository,
    income_repo: IncomeRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    file_name: str,
    content: bytes,
    source: str,
    parsed: ParseResult,
) -> ImportResult:
    if not parsed.income:
        first = parsed.errors[0].message if parsed.errors else ""
        raise EmptyImportError(
            "Nenhum provento no arquivo (compras e vendas vêm do Excel de Negociação). " + first
        )
    check_income_ranges(parsed.income)
    file_hash = hashlib.sha256(content).hexdigest()
    safe_name = clean_file_name(file_name)

    repo.lock_user(user_id)
    existing = repo.find_import_by_hash(user_id, file_hash)
    if existing is not None:
        return _already_imported(existing.id, existing.file_name, source, "income", parsed)

    require_room(income_repo.count(user_id), len(parsed.income), MAX_INCOME_PER_USER)
    keys = income_dedupe_keys(parsed.income)
    known = income_repo.existing_keys(user_id, keys)
    new = [(event, key) for event, key in zip(parsed.income, keys, strict=True) if key not in known]
    row = repo.add_import(
        user_id=user_id,
        source=source,
        file_name=safe_name,
        file_sha256=file_hash,
        trades_read=len(parsed.income),
        trades_inserted=0,
    )
    inserted = len(income_repo.add_events(user_id, row.id, new))
    row.trades_inserted = inserted
    audit.record(user_id, "import.created", f"{safe_name}: {inserted} provento(s) novo(s)")
    return ImportResult(
        import_id=row.id,
        source=source,
        kind="income",
        file_name=safe_name,
        trades_read=len(parsed.income),
        inserted=inserted,
        duplicates=len(parsed.income) - inserted,
        already_imported=False,
        errors=tuple(parsed.errors),
    )


def _already_imported(
    import_id: uuid.UUID, file_name: str, source: str, kind: str, parsed: ParseResult
) -> ImportResult:
    read = len(parsed.income) if kind == "income" else len(parsed.trades)
    return ImportResult(
        import_id=import_id,
        source=source,
        kind=kind,
        file_name=file_name,
        trades_read=read,
        inserted=0,
        duplicates=read,
        already_imported=True,
        errors=tuple(parsed.errors),
    )


def delete_import(
    repo: LedgerRepository, audit: AuditRepository, user_id: uuid.UUID, import_id: uuid.UUID
) -> None:
    repo.lock_user(user_id)
    row = repo.get_import(user_id, import_id)
    if row is None:
        raise ImportNotFoundError("Importação não encontrada.")
    file_name = row.file_name
    # Proventos importados saem junto (ON DELETE CASCADE em income_events.import_id).
    repo.delete_import(user_id, import_id)
    try:
        build_portfolio(repo.list_trades(user_id))
    except DomainError:
        raise ImportInUseError(
            "Não é possível desfazer: lançamentos de outras importações dependem desta."
        ) from None
    audit.record(user_id, "import.deleted", file_name)


def load_portfolio(repo: LedgerRepository, user_id: uuid.UUID) -> PortfolioPreview:
    trades = repo.list_trades(user_id)
    return PortfolioPreview(
        source="ledger", trades_read=len(trades), errors=(), state=build_portfolio(trades)
    )
