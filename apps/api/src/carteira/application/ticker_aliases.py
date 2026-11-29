"""Troca de código (de-para), ADR 0013: TRPL4 → ISAE4, NUBR33 → ROXO34.

- `add_alias`: registra a troca da pessoa e reescreve, em todas as carteiras dela, as
  negociações, eventos e proventos do código antigo (guardando o anterior), levando classe,
  cadastro, preço teto e metas junto. O ledger de cada carteira é conferido de novo: se a
  junção não fechar, nada é gravado. Só para troca 1 para 1 (proporção diferente é
  desdobro ou grupamento).
- `remove_alias`: desfaz a troca nas linhas que ela mudou.
- `renamed`: aplica as trocas a entradas novas (importação, lançamento à mão). A chave de
  deduplicação de uma linha importada continua sendo a do código original (calculada antes),
  então reimportar um extrato antigo não duplica nada.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    LedgerRepository,
    TickerAliasRepository,
)
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import CorporateEvent, Trade, normalize_ticker
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.ticker_alias import check_alias, resolve

MAX_ALIASES = 100


class AliasNotFoundError(DomainError):
    """Troca de código que a pessoa não tem."""


class AliasConflictError(DomainError):
    """A troca deixaria um ledger que não fecha (ex.: venda sem posição)."""


@dataclass(frozen=True, slots=True)
class AliasView:
    old: str
    new: str


@dataclass(frozen=True, slots=True)
class AliasResult:
    old: str
    new: str
    rows: int  # negociações, eventos e proventos mudados


def renamed[E: (Trade, CorporateEvent, IncomeEvent)](
    entries: Sequence[E], mapping: Mapping[str, str]
) -> list[E]:
    """As mesmas entradas com o código de hoje (sem troca registrada, iguais)."""
    if not mapping:
        return list(entries)
    return [
        replace(entry, ticker=target)
        if (target := resolve(mapping, entry.ticker)) != entry.ticker
        else entry
        for entry in entries
    ]


def list_aliases(aliases: TickerAliasRepository, user_id: uuid.UUID) -> list[AliasView]:
    return [AliasView(row.old_ticker, row.new_ticker) for row in aliases.list_rows(user_id)]


def _check_ledgers(
    ledger: LedgerRepository, portfolios: PortfolioRepository, user_id: uuid.UUID
) -> None:
    """Cada carteira da pessoa continua fechando depois da troca (senão, nada grava)."""
    for portfolio in portfolios.list_rows(user_id):
        entries = ledger.for_portfolio(portfolio.id).list_ledger(user_id)
        try:
            build_portfolio(entries)
        except DomainError as exc:
            msg = f"A troca não fecha na carteira {portfolio.name}: {exc}"
            raise AliasConflictError(msg) from None


def add_alias(  # noqa: PLR0917 - repositórios e os dois códigos
    ledger: LedgerRepository,
    portfolios: PortfolioRepository,
    aliases: TickerAliasRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    old: str,
    new: str,
) -> AliasResult:
    old_code, new_code = normalize_ticker(old), normalize_ticker(new)
    ledger.lock_user(user_id)
    mapping = aliases.mapping(user_id)
    if old_code not in mapping and len(mapping) >= MAX_ALIASES:
        msg = f"No máximo {MAX_ALIASES} trocas de código."
        raise AliasConflictError(msg)
    previous = mapping.pop(old_code, None)
    check_alias(mapping, old_code, new_code)
    if previous is not None:  # trocar o destino: desfaz a anterior antes
        aliases.restore(user_id, old_code, resolve(mapping, previous))
    aliases.save(user_id, old_code, new_code)
    target = resolve({**mapping, old_code: new_code}, old_code)
    rows = aliases.rename(user_id, old_code, target)
    _check_ledgers(ledger, portfolios, user_id)
    audit.record(user_id, "asset.ticker_renamed", f"{old_code} → {new_code}: {rows} linha(s)")
    return AliasResult(old_code, new_code, rows)


def remove_alias(  # noqa: PLR0917 - repositórios e o código
    ledger: LedgerRepository,
    portfolios: PortfolioRepository,
    aliases: TickerAliasRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    old: str,
) -> int:
    old_code = normalize_ticker(old)
    ledger.lock_user(user_id)
    mapping = aliases.mapping(user_id)
    target = resolve(mapping, old_code)
    if aliases.delete(user_id, old_code) is None:
        msg = "Troca de código não encontrada."
        raise AliasNotFoundError(msg)
    rows = aliases.restore(user_id, old_code, target)
    _check_ledgers(ledger, portfolios, user_id)
    audit.record(user_id, "asset.ticker_rename_undone", f"{old_code}: {rows} linha(s)")
    return rows
