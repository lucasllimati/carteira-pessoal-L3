"""Casos de uso do ledger persistido: importar arquivo, listar, desfazer e ler a carteira.

Idempotência (regra pipelines.md):
- arquivo idêntico (mesmo SHA-256) para o mesmo usuário → "já importado", nada muda;
- cada lançamento tem `dedupe_key` determinística; reenviar períodos sobrepostos só
  insere o que é novo. Lançamentos idênticos dentro de um mesmo arquivo (duas compras
  iguais no mesmo dia) são diferenciados pela ordem de ocorrência no arquivo.
- Limitação: o mesmo negócio vindo de fontes diferentes (Excel da B3 sem custos e
  CSV com custos) gera chaves diferentes; não misture as duas fontes para o mesmo
  período até existir a conciliação.

Toda importação ou exclusão revalida o ledger inteiro com `build_portfolio`: se ficar
inconsistente (venda maior que a posição, day trade), o erro sobe e a transação
inteira é desfeita.
"""

import hashlib
import unicodedata
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.connectors.base import ParseError
from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.application.portfolio_preview import PortfolioPreview, parse_file
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade
from carteira.domain.portfolio.position import build_portfolio


class EmptyImportError(DomainError):
    """Arquivo sem nenhum lançamento válido."""


class ImportNotFoundError(DomainError):
    """Importação inexistente ou de outro usuário."""


class ImportInUseError(DomainError):
    """Desfazer a importação deixaria o ledger inconsistente."""


class ValueOutOfRangeError(DomainError):
    """Valor que não cabe nas colunas do banco."""


# Limites das colunas NUMERIC (ver models.py): parte inteira de cada uma.
_MAX_QUANTITY = Decimal(10) ** 18
_MAX_UNIT_PRICE = Decimal(10) ** 12
_MAX_FEES = Decimal(10) ** 18


@dataclass(frozen=True, slots=True)
class ImportResult:
    import_id: uuid.UUID
    source: str
    file_name: str
    trades_read: int
    inserted: int
    duplicates: int
    already_imported: bool
    errors: tuple[ParseError, ...]


def _normalized(value: Decimal) -> str:
    return format(value.normalize(), "f")


def dedupe_keys(trades: Sequence[Trade]) -> list[str]:
    seen: Counter[tuple[str, ...]] = Counter()
    keys: list[str] = []
    for trade in trades:
        natural = (
            trade.trade_date.isoformat(),
            trade.ticker,
            trade.side.value,
            _normalized(trade.quantity),
            _normalized(trade.unit_price.amount),
            _normalized(trade.fees.amount),
            trade.unit_price.currency.value,
        )
        seen[natural] += 1
        payload = "|".join((*natural, str(seen[natural])))
        keys.append(hashlib.sha256(payload.encode()).hexdigest())
    return keys


def _clean_file_name(raw: str) -> str:
    cleaned = "".join(c for c in raw if not unicodedata.category(c).startswith("C"))
    return cleaned.strip()[-255:] or "arquivo"


def _check_ranges(trades: Sequence[Trade]) -> None:
    for trade in trades:
        if (
            trade.quantity >= _MAX_QUANTITY
            or trade.unit_price.amount >= _MAX_UNIT_PRICE
            or trade.fees.amount >= _MAX_FEES
        ):
            raise ValueOutOfRangeError("Valores do arquivo fora do intervalo aceito.")


def import_file(
    repo: LedgerRepository, user_id: uuid.UUID, file_name: str, content: bytes
) -> ImportResult:
    source, parsed = parse_file(file_name, content)
    if not parsed.trades:
        first = parsed.errors[0].message if parsed.errors else "Arquivo vazio."
        raise EmptyImportError(f"Nenhum lançamento válido no arquivo. {first}")
    _check_ranges(parsed.trades)
    file_hash = hashlib.sha256(content).hexdigest()
    safe_name = _clean_file_name(file_name)

    repo.lock_user(user_id)
    existing = repo.find_import_by_hash(user_id, file_hash)
    if existing is not None:
        return ImportResult(
            import_id=existing.id,
            source=source,
            file_name=existing.file_name,
            trades_read=len(parsed.trades),
            inserted=0,
            duplicates=len(parsed.trades),
            already_imported=True,
            errors=tuple(parsed.errors),
        )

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
    return ImportResult(
        import_id=row.id,
        source=source,
        file_name=safe_name,
        trades_read=len(parsed.trades),
        inserted=inserted,
        duplicates=len(parsed.trades) - inserted,
        already_imported=False,
        errors=tuple(parsed.errors),
    )


def delete_import(repo: LedgerRepository, user_id: uuid.UUID, import_id: uuid.UUID) -> None:
    repo.lock_user(user_id)
    if repo.get_import(user_id, import_id) is None:
        raise ImportNotFoundError("Importação não encontrada.")
    repo.delete_import(user_id, import_id)
    try:
        build_portfolio(repo.list_trades(user_id))
    except DomainError:
        raise ImportInUseError(
            "Não é possível desfazer: lançamentos de outras importações dependem desta."
        ) from None


def load_portfolio(repo: LedgerRepository, user_id: uuid.UUID) -> PortfolioPreview:
    trades = repo.list_trades(user_id)
    return PortfolioPreview(
        source="ledger", trades_read=len(trades), errors=(), state=build_portfolio(trades)
    )
