"""Visão da família (ADR 0018): dar, tirar e usar o acesso de leitura a uma carteira.

- O dono escolhe a carteira e a conta (pelo e-mail) que pode ver. Dar acesso pede a senha
  de novo (e o código do 2FA, se ligado, na rota).
- Quem vê não altera nada: as rotas próprias só leem. De Finanças saem só totais do mês,
  e só com a permissão própria do acesso (`allow_finance`, ADR 0026). O relatório do mês tem
  a dele (`allow_report`, ADR 0047).
- O acesso sai quando o dono tira, quando quem vê sai, ou quando a carteira ou uma das
  contas é apagada.
- Cada abertura entra na auditoria do dono, com o e-mail abreviado; há tetos por dia
  (por acesso e por dono). Dar acesso também tem teto diário: cada um escreve na
  atividade de quem recebe.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import AuditRepository, UserRepository
from carteira.adapters.persistence.shares import ShareEntry, ShareRepository
from carteira.application.account import verify_current_password
from carteira.application.auth import InvalidEmailError, normalize_email
from carteira.application.portfolios import PortfolioNotFoundError
from carteira.domain.errors import DomainError
from carteira.domain.sharing import (
    MAX_GRANTS_PER_DAY,
    MAX_SHARES,
    MAX_VIEWS_PER_DAY,
    MAX_VIEWS_PER_SHARE,
    mask_email,
)

VIEWED = "share.viewed"
FAMILY_VIEW = " na visão consolidada"
GRANTED = "share.granted"
_DAY = timedelta(days=1)


class ShareNotFoundError(DomainError):
    """Acesso inexistente ou de outras pessoas (a rota responde 404)."""


class PersonNotFoundError(DomainError):
    """Não há conta com o e-mail informado."""


class InvalidShareError(DomainError):
    """Consigo mesmo, repetido ou acessos demais."""


class TooManyViewsError(DomainError):
    """Teto diário de aberturas atingido."""


@dataclass(frozen=True, slots=True)
class Repositories:
    shares: ShareRepository
    portfolios: PortfolioRepository
    users: UserRepository
    audit: AuditRepository


@dataclass(frozen=True, slots=True)
class Grant:
    portfolio_id: uuid.UUID
    email: str
    allow_quotes: bool
    allow_finance: bool
    password: str
    allow_report: bool = False


@dataclass(frozen=True, slots=True)
class Access:
    """O que a rota de leitura precisa para montar a carteira de outra pessoa."""

    owner_id: uuid.UUID
    portfolio_id: uuid.UUID
    portfolio_name: str
    owner_email: str
    allow_quotes: bool
    allow_finance: bool


def grant(repos: Repositories, user_id: uuid.UUID, wanted: Grant, now: datetime) -> uuid.UUID:
    verify_current_password(repos.users, user_id, wanted.password)
    repos.portfolios.lock_user(user_id)  # o teto e a repetição não passam por corrida
    if repos.audit.count_since(user_id, GRANTED, now - _DAY) >= MAX_GRANTS_PER_DAY:
        raise InvalidShareError("Você já deu muitos acessos hoje. Tente de novo amanhã.")
    portfolio = repos.portfolios.get(user_id, wanted.portfolio_id)
    if portfolio is None:
        raise PortfolioNotFoundError("Carteira não encontrada.")
    try:
        email = normalize_email(wanted.email)
    except InvalidEmailError as exc:
        raise InvalidShareError(str(exc)) from None
    viewer = repos.users.get_by_email(email)
    if viewer is None:
        raise PersonNotFoundError("Não há conta com esse e-mail neste app.")
    if viewer.id == user_id:
        raise InvalidShareError("Esse e-mail é o seu. Informe o de outra pessoa.")
    if repos.shares.exists(user_id, portfolio.id, viewer.id):
        raise InvalidShareError(
            "Essa pessoa já pode ver esta carteira. Para mudar o que ela vê, tire o acesso e "
            "dê de novo."
        )
    if repos.shares.count_given(user_id) >= MAX_SHARES:
        raise InvalidShareError(f"Você pode manter até {MAX_SHARES} acessos. Tire um antes.")
    row = repos.shares.add(
        user_id,
        portfolio.id,
        viewer.id,
        allow_quotes=wanted.allow_quotes,
        allow_finance=wanted.allow_finance,
        allow_report=wanted.allow_report,
    )
    extras = ", com cotações" if wanted.allow_quotes else ""
    extras += ", com os totais de Finanças" if wanted.allow_finance else ""
    extras += ", com o relatório do mês" if wanted.allow_report else ""
    repos.audit.record(
        user_id,
        GRANTED,
        f"Carteira “{portfolio.name}” compartilhada com {mask_email(email)}{extras}",
    )
    owner = mask_email(_email_of(repos.users, user_id))
    repos.audit.record(viewer.id, "share.received", f"{owner} passou a mostrar uma carteira a você")
    return row.id


def remove(repos: Repositories, person_id: uuid.UUID, share_id: uuid.UUID) -> None:
    """O dono tira o acesso, ou quem vê sai; as duas auditorias registram."""
    row = repos.shares.involving(person_id, share_id)
    if row is None:
        raise ShareNotFoundError("Acesso não encontrado.")
    owner_id, viewer_id = row.user_id, row.viewer_id
    portfolio = repos.portfolios.get(owner_id, row.portfolio_id)
    name = "" if portfolio is None else portfolio.name
    owner = mask_email(_email_of(repos.users, owner_id))
    viewer = mask_email(_email_of(repos.users, viewer_id))
    repos.shares.delete(row)
    if person_id == owner_id:
        repos.audit.record(owner_id, "share.revoked", f"Acesso de {viewer} a “{name}” retirado")
        repos.audit.record(viewer_id, "share.ended", f"{owner} retirou o seu acesso")
    else:
        repos.audit.record(owner_id, "share.left", f"{viewer} deixou de ver “{name}”")
        repos.audit.record(viewer_id, "share.left", f"Você deixou de ver a carteira de {owner}")


def open_shared(
    repos: Repositories,
    viewer_id: uuid.UUID,
    share_id: uuid.UUID,
    now: datetime,
    *,
    family_view: bool = False,
    finance: bool = False,
    report: bool = False,
) -> None:
    """Confere o acesso e registra a abertura na auditoria do dono.

    `family_view` diz ao dono que a leitura veio da visão consolidada (ADR 0021); o teto
    por acesso soma as aberturas de todas as telas. `finance`: os totais de Finanças
    (ADR 0026); `report`: o relatório do mês (ADR 0047). Sem a permissão do dono, o mesmo erro
    de acesso inexistente.
    """
    entry = _received(repos, viewer_id, share_id, finance=finance, report=report)
    owner_id = entry.row.user_id
    viewer = mask_email(_email_of(repos.users, viewer_id))
    plain = f"{viewer} abriu a carteira “{entry.portfolio_name}”"
    # O tipo vem no começo: a auditoria corta textos longos pelo fim.
    finance_view = f"Totais de Finanças vistos por {viewer}, pela carteira “{entry.portfolio_name}”"
    report_view = f"Relatório do mês visto por {viewer}, pela carteira “{entry.portfolio_name}”"
    detail = plain + FAMILY_VIEW if family_view else plain
    if finance or report:
        detail = finance_view if finance else report_view
    since = now - _DAY
    this_share = sum(
        repos.audit.count_since(owner_id, VIEWED, since, detail=text)
        for text in (plain, plain + FAMILY_VIEW, finance_view, report_view)
    )
    if (
        this_share >= MAX_VIEWS_PER_SHARE
        or repos.audit.count_since(owner_id, VIEWED, since) >= MAX_VIEWS_PER_DAY
    ):
        raise TooManyViewsError("Muitas aberturas hoje. Tente de novo amanhã.")
    repos.audit.record(owner_id, VIEWED, detail)
    repos.shares.mark_viewed(viewer_id, share_id, now)


def check_access(
    repos: Repositories,
    viewer_id: uuid.UUID,
    share_id: uuid.UUID,
    *,
    finance: bool = False,
    report: bool = False,
) -> Access:
    """Reconferido na hora de ler: o acesso pode ter saído depois do registro."""
    return _access(_received(repos, viewer_id, share_id, finance=finance, report=report))


def _received(
    repos: Repositories, viewer_id: uuid.UUID, share_id: uuid.UUID, *, finance: bool, report: bool
) -> ShareEntry:
    entry = repos.shares.received_one(viewer_id, share_id)
    if (
        entry is None
        or (finance and not entry.row.allow_finance)
        or (report and not entry.row.allow_report)
    ):
        raise ShareNotFoundError("Acesso não encontrado.")
    return entry


def _access(entry: ShareEntry) -> Access:
    return Access(
        owner_id=entry.row.user_id,
        portfolio_id=entry.row.portfolio_id,
        portfolio_name=entry.portfolio_name,
        owner_email=entry.email,
        allow_quotes=entry.row.allow_quotes,
        allow_finance=entry.row.allow_finance,
    )


def _email_of(users: UserRepository, user_id: uuid.UUID) -> str:
    row = users.get(user_id)
    return "" if row is None else row.email
