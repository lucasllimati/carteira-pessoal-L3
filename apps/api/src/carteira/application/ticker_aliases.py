"""Troca de código (de-para), ADR 0013: TRPL4 → ISAE4, NUBR33 → ROXO34.

Regra única: toda negociação, evento e provento guarda o código com que entrou (o do
arquivo ou o digitado), e o código de hoje é sempre `resolve(trocas, original)`.

- `add_alias`: registra (ou redireciona) a troca, junta classe, cadastro, preço teto e
  metas no código novo e recalcula as linhas da pessoa em todas as carteiras. O ledger de
  cada carteira é conferido de novo: se a junção não fechar, nada é gravado. Só para
  troca 1 para 1 (proporção diferente é desdobro ou grupamento).
- `remove_alias`: apaga a troca e recalcula as linhas (cadeias desfeitas em qualquer ordem).
- `renamed`: as entradas novas com o código de hoje, para validar e comparar antes de gravar.
- `known_flags`: a linha do arquivo já está gravada com o código do arquivo ou com qualquer
  outro código do mesmo papel (o extrato baixado de novo pode trazer TRPL4 ou ISAE4).
"""

import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    LedgerRepository,
    TickerAliasRepository,
)
from carteira.application.dedupe import key_for
from carteira.core import plural
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import CorporateEvent, Trade, normalize_ticker
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.ticker_alias import check_alias, code_groups, equivalents, resolve

MAX_ALIASES = 100
_KEY_BATCH = 5000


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
    rows: int  # negociações, eventos e proventos que mudaram de código
    twins: int = 0  # negociações juntadas que parecem repetir outra (conferir)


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


def known_flags[E: (Trade, CorporateEvent, IncomeEvent)](
    entries: Sequence[E],
    fields_of: Callable[[E], tuple[str, ...]],
    mapping: Mapping[str, str],
    existing: Callable[[Iterable[str]], set[str]],
) -> list[bool]:
    """Para cada entrada, se ela já está gravada (ver `known_keys`)."""
    return [key is not None for key in known_keys(entries, fields_of, mapping, existing)]


def known_keys[E: (Trade, CorporateEvent, IncomeEvent)](
    entries: Sequence[E],
    fields_of: Callable[[E], tuple[str, ...]],
    mapping: Mapping[str, str],
    existing: Callable[[Iterable[str]], set[str]],
) -> list[str | None]:
    """Para cada entrada, a chave gravada que a reconhece. A chave sai dos campos da linha, código
    incluído, então a mesma operação tem uma chave por código do mesmo papel: todas são
    conferidas, com a numeração das linhas repetidas contada no código do arquivo. Cada
    chave gravada reconhece uma linha só, então duas linhas iguais com códigos diferentes
    no mesmo arquivo não somem juntas. Custo: uma chave por linha, mais uma por código
    equivalente nas linhas de papéis com troca (no máximo `MAX_GROUP`)."""
    groups = code_groups(mapping)
    seen: Counter[tuple[str, ...]] = Counter()
    options: list[list[str]] = []
    for entry in entries:
        fields = fields_of(entry)
        seen[fields] += 1
        keys = [key_for(fields, seen[fields])]
        for code in sorted(groups.get(entry.ticker, frozenset()) - {entry.ticker}):
            keys.append(key_for(fields_of(replace(entry, ticker=code)), seen[fields]))
        options.append(keys)
    wanted = sorted({key for keys in options for key in keys})
    stored: set[str] = set()
    for start in range(0, len(wanted), _KEY_BATCH):
        stored |= existing(wanted[start : start + _KEY_BATCH])
    used: set[str] = set()
    found: list[str | None] = []
    for keys in options:
        match = next((key for key in keys if key in stored and key not in used), None)
        if match is not None:
            used.add(match)
        found.append(match)
    return found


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
        except DomainError:
            msg = (
                f"A troca não fecha na carteira {portfolio.name}: alguma venda ficaria maior "
                "que a posição, ou os códigos têm moedas diferentes."
            )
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
    mapping.pop(old_code, None)  # redirecionar: a troca anterior sai da conta
    check_alias(mapping, old_code, new_code)
    joined = equivalents(mapping, old_code)  # o antigo e os que já levavam a ele
    mapping[old_code] = new_code
    aliases.save(user_id, old_code, new_code)
    target = resolve(mapping, old_code)
    aliases.merge_settings(user_id, old_code, target)
    rows = aliases.reapply(user_id, mapping)
    _check_ledgers(ledger, portfolios, user_id)
    twins = aliases.twin_trades(user_id, target, joined)
    audit.record(
        user_id, "asset.ticker_renamed", f"{old_code} → {new_code}: {plural.count(rows, 'linha')}"
    )
    return AliasResult(old_code, new_code, rows, twins)


def remove_alias(  # noqa: PLR0917 - repositórios e o código
    ledger: LedgerRepository,
    portfolios: PortfolioRepository,
    aliases: TickerAliasRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    old: str,
) -> int:
    """Desfaz a troca: as linhas que entraram com o código antigo voltam a ele (as que
    entraram depois da troca também). Classe e cadastro juntados ficam no código novo."""
    old_code = normalize_ticker(old)
    ledger.lock_user(user_id)
    if aliases.delete(user_id, old_code) is None:
        msg = "Troca de código não encontrada."
        raise AliasNotFoundError(msg)
    mapping = aliases.mapping(user_id)
    rows = aliases.reapply(user_id, mapping)
    _check_ledgers(ledger, portfolios, user_id)
    audit.record(
        user_id, "asset.ticker_rename_undone", f"{old_code}: {plural.count(rows, 'linha')}"
    )
    return rows
