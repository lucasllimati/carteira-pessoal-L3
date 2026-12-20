"""Códigos agrupados nos totais de proventos (ADR 0029).

- `income_groups`: código → principal, para somar os proventos.
- `list_groups`: os agrupamentos que valem para os códigos da carteira (automáticos e à
  mão) e os códigos que a pessoa deixou separados.
- `set_group`: agrupa `ticker` com `parent` (ou deixa separado, se forem iguais).
- `remove_group`: apaga a escolha feita à mão; volta a valer o automático.
- `income_parts`: quanto cada código do grupo pagou, para o detalhe.
Nada aqui muda o ledger: extrato, posição, IR e IRPF seguem com o código original.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from carteira.adapters.persistence.repositories import (
    AssetGroupRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.domain.asset_group import MAX_GROUPS, InvalidGroupError, check_group, parents
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent, income_by_ticker
from carteira.domain.ledger import normalize_ticker
from carteira.domain.money import Currency, Money


class GroupNotFoundError(DomainError):
    """A pessoa não tem esse agrupamento feito à mão."""


@dataclass(frozen=True, slots=True)
class GroupView:
    ticker: str
    parent: str  # igual a `ticker` = separado
    automatic: bool


@dataclass(frozen=True, slots=True)
class CodePart:
    ticker: str
    total: Money


def list_groups(
    repo: AssetGroupRepository, user_id: uuid.UUID, codes: Iterable[str]
) -> list[GroupView]:
    manual = repo.mapping(user_id)
    found = parents(codes, manual)
    views = [
        GroupView(code, parent, automatic=code not in manual) for code, parent in found.items()
    ]
    views += [
        GroupView(code, code, automatic=False) for code, parent in manual.items() if parent == code
    ]
    views += [
        GroupView(code, parent, automatic=False)
        for code, parent in manual.items()
        if parent != code and code not in found
    ]
    return sorted(views, key=lambda view: (view.parent, view.ticker))


def income_groups(
    repo: AssetGroupRepository, user_id: uuid.UUID, codes: Iterable[str]
) -> dict[str, str]:
    """Código → principal para os códigos da carteira (automático + o que a pessoa fez)."""
    return parents(codes, repo.mapping(user_id))


def set_group(  # noqa: PLR0917 - repositórios, os dois códigos e os da carteira
    ledger: LedgerRepository,
    repo: AssetGroupRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
    parent: str,
    codes: Iterable[str] = (),
) -> GroupView:
    """Sob a trava da pessoa: duas abas não criam juntas uma cadeia que cada uma recusaria."""
    code, top = normalize_ticker(ticker), normalize_ticker(parent)
    ledger.lock_user(user_id)
    manual = repo.mapping(user_id)
    if code not in manual and len(manual) >= MAX_GROUPS:
        raise InvalidGroupError(f"No máximo {MAX_GROUPS} agrupamentos.")
    check_group(manual, code, top, parents({*codes, code, top}, manual))
    repo.save(user_id, code, top)
    action = "separado" if code == top else f"com {top}"
    audit.record(user_id, "asset.grouped", f"{code} {action}")
    return GroupView(code, top, automatic=False)


def remove_group(
    ledger: LedgerRepository,
    repo: AssetGroupRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
) -> None:
    code = normalize_ticker(ticker)
    ledger.lock_user(user_id)
    if not repo.delete(user_id, code):
        raise GroupNotFoundError("Agrupamento não encontrado.")
    audit.record(user_id, "asset.group_removed", code)


def income_parts(
    events: Sequence[IncomeEvent], mapping: Mapping[str, str]
) -> dict[tuple[str, Currency], list[CodePart]]:
    """Por (principal, moeda), quanto cada código pagou; só nos grupos com outro código."""
    members: dict[tuple[str, Currency], list[CodePart]] = defaultdict(list)
    for (code, currency), total in income_by_ticker(events).items():
        members[(mapping.get(code, code), currency)].append(CodePart(code, total))
    return {
        key: sorted(found, key=lambda part: (part.ticker != key[0], part.ticker))
        for key, found in members.items()
        if any(part.ticker != key[0] for part in found)
    }
