"""Carteiras da pessoa (ADR 0009): criar, renomear, tornar principal e apagar.

- Até `MAX_PORTFOLIOS` por pessoa: os tetos de lançamentos, proventos etc. valem por
  carteira, então o número de carteiras também tem teto.
- Nome de 1 a `MAX_NAME` caracteres, normalizado (NFKC, espaços), sem caracteres de
  controle e sem formato de agência, conta, cartão ou CPF (`looks_like_account`).
- Nome único por pessoa (sem diferenciar maiúsculas): o seletor nunca mostra duas
  carteiras com o mesmo nome (uma importação real não cai na carteira errada).
- A principal é a do imposto e da reserva: nunca é apagada; trocar a principal muda o IR.
- Apagar pede a senha (e o código do 2FA, se ligado, na rota): leva tudo da carteira e
  não dá para desfazer; uma sessão roubada sozinha não basta.
- Criar, apagar e trocar a principal travam a pessoa (o mesmo lock das importações):
  uma importação em andamento nunca perde a carteira no meio.
- Cada mudança vai para a auditoria, com o nome e sem valores.
"""

import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime

from carteira.adapters.persistence.models import PortfolioRow
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import AuditRepository, UserRepository
from carteira.application.account import verify_current_password
from carteira.application.holdings import looks_like_account
from carteira.domain.errors import DomainError

MAX_PORTFOLIOS = 10
MAX_NAME = 60


class PortfolioNotFoundError(DomainError):
    """Carteira inexistente ou de outra pessoa (a rota responde 404)."""


class InvalidPortfolioError(DomainError):
    """Nome inválido ou carteiras demais."""


class MainPortfolioError(DomainError):
    """A ação não vale para a carteira principal."""


@dataclass(frozen=True, slots=True)
class PortfolioView:
    id: uuid.UUID
    name: str
    is_main: bool
    assets: int
    created_at: datetime


def clean_name(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw)
    if any(unicodedata.category(c).startswith("C") for c in text):
        raise InvalidPortfolioError(
            "O nome não pode ter quebras de linha nem caracteres especiais."
        )
    text = " ".join(text.split())
    if not text:
        raise InvalidPortfolioError("Dê um nome à carteira.")
    if len(text) > MAX_NAME:
        raise InvalidPortfolioError(f"O nome pode ter até {MAX_NAME} caracteres.")
    if looks_like_account(text):
        raise InvalidPortfolioError(
            "O nome parece ter número de conta, cartão ou CPF. Use um nome sem esses números."
        )
    return text


def _require_unique(
    repo: PortfolioRepository, user_id: uuid.UUID, name: str, keep: uuid.UUID | None = None
) -> None:
    wanted = name.casefold()
    if any(row.name.casefold() == wanted and row.id != keep for row in repo.list_rows(user_id)):
        raise InvalidPortfolioError("Já existe uma carteira com esse nome. Escolha outro.")


def _view(row: PortfolioRow, assets: int) -> PortfolioView:
    return PortfolioView(row.id, row.name, row.is_main, assets, row.created_at)


def list_portfolios(repo: PortfolioRepository, user_id: uuid.UUID) -> list[PortfolioView]:
    counts = repo.asset_counts(user_id)
    return [_view(row, counts.get(row.id, 0)) for row in repo.list_rows(user_id)]


def _owned(repo: PortfolioRepository, user_id: uuid.UUID, portfolio_id: uuid.UUID) -> PortfolioRow:
    row = repo.get(user_id, portfolio_id)
    if row is None:
        raise PortfolioNotFoundError("Carteira não encontrada.")
    return row


def _assets(repo: PortfolioRepository, user_id: uuid.UUID, portfolio_id: uuid.UUID) -> int:
    return repo.asset_counts(user_id).get(portfolio_id, 0)


def create(
    repo: PortfolioRepository, audit: AuditRepository, user_id: uuid.UUID, raw_name: str
) -> PortfolioView:
    name = clean_name(raw_name)
    repo.lock_user(user_id)
    _require_unique(repo, user_id, name)
    if repo.count(user_id) >= MAX_PORTFOLIOS:
        raise InvalidPortfolioError(f"Cada pessoa pode ter até {MAX_PORTFOLIOS} carteiras.")
    row = repo.add(user_id, name)
    audit.record(user_id, "portfolio.created", f"Carteira criada: {name}")
    return _view(row, 0)


def rename(
    repo: PortfolioRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    portfolio_id: uuid.UUID,
    raw_name: str,
) -> PortfolioView:
    name = clean_name(raw_name)
    old = _owned(repo, user_id, portfolio_id).name
    _require_unique(repo, user_id, name, keep=portfolio_id)
    repo.rename(user_id, portfolio_id, name)
    audit.record(user_id, "portfolio.renamed", f"Carteira renomeada: {old} → {name}")
    row = _owned(repo, user_id, portfolio_id)
    return _view(row, _assets(repo, user_id, portfolio_id))


def make_main(
    repo: PortfolioRepository, audit: AuditRepository, user_id: uuid.UUID, portfolio_id: uuid.UUID
) -> PortfolioView:
    repo.lock_user(user_id)
    row = _owned(repo, user_id, portfolio_id)
    if not row.is_main:
        repo.make_main(user_id, portfolio_id)
        audit.record(
            user_id, "portfolio.main_changed", f"Carteira principal (a do imposto): {row.name}"
        )
    return _view(_owned(repo, user_id, portfolio_id), _assets(repo, user_id, portfolio_id))


def remove(
    repo: PortfolioRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    portfolio_id: uuid.UUID,
    *,
    users: UserRepository,
    password: str,
) -> None:
    repo.lock_user(user_id)
    row = _owned(repo, user_id, portfolio_id)
    verify_current_password(users, user_id, password)
    if row.is_main:
        raise MainPortfolioError(
            "A carteira principal não pode ser apagada. Torne outra carteira a principal antes."
        )
    repo.delete(user_id, portfolio_id)
    audit.record(user_id, "portfolio.deleted", f"Carteira apagada: {row.name}")
