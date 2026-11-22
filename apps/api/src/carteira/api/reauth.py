"""Confirmações pedidas de novo dentro da sessão: a senha e o código do 2FA.

Usadas por /account (encerrar sessões, apagar a conta) e /account/2fa (ligar, desligar,
gerar códigos). As duas contam no limitador de reautenticação (separado do login), uma
chave por pessoa: 5 tentativas em 15 min. A tentativa conta **antes** de conferir
(pedidos em paralelo não furam) e a chave zera quando a ação dá certo, então quem não
errou nunca leva 429.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from fastapi import HTTPException, Request, status

from carteira.adapters.persistence.repositories import TwoFactorRepository, UserRepository
from carteira.api.throttle import MAX_FAILURES, LoginThrottle
from carteira.application import account
from carteira.application import two_factor as second_step
from carteira.core.config import Settings
from carteira.core.crypto import DecryptionError, master_key_ready
from carteira.core.security import HashingBusyError

_TOO_MANY = "Muitas tentativas. Aguarde alguns minutos e tente de novo."


def _attempt(request: Request, key: str) -> LoginThrottle:
    throttle: LoginThrottle = request.app.state.reauth_throttle
    if not throttle.attempt({key: MAX_FAILURES}):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    return throttle


@contextmanager
def password_check(request: Request, user_id: uuid.UUID) -> Iterator[None]:
    """Senha pedida de novo; a rota não vira oráculo de senha nem com um flood de logins."""
    key = f"reauth:{user_id}"
    throttle = _attempt(request, key)
    try:
        yield
    except account.WrongPasswordError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Serviço ocupado. Tente de novo em instantes."
        ) from None
    throttle.reset(key)


def master_key(settings: Settings) -> str:
    """A chave mestra do ambiente, ou 503 com a explicação (nunca um erro genérico)."""
    key = settings.app_master_key.get_secret_value()
    if not master_key_ready(key):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "A verificação em duas etapas precisa da chave de cifra do servidor "
            "(APP_MASTER_KEY). Configure-a e reinicie a API.",
        )
    return key


@contextmanager
def code_check(request: Request, user_id: uuid.UUID, settings: Settings) -> Iterator[str]:
    """Bloco de uma operação do 2FA: entrega a chave mestra e traduz os erros."""
    master = master_key(settings)
    key = f"2fa-code:{user_id}"
    throttle = _attempt(request, key)
    try:
        yield master
    except second_step.InvalidCodeError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except second_step.TwoFactorError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except DecryptionError:
        # Chave mestra trocada: o segredo gravado não abre mais.
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "A chave de cifra do servidor (APP_MASTER_KEY) mudou: o segredo do 2FA não abre.",
        ) from None
    throttle.reset(key)


def confirm_code_if_enabled(
    request: Request,
    user_id: uuid.UUID,
    *,
    settings: Settings,
    users: UserRepository,
    repo: TwoFactorRepository,
    code: str | None,
) -> None:
    """Com o 2FA ligado, ações sensíveis pedem também o código (sem 2FA, nada muda)."""
    if not second_step.is_enabled(repo, user_id):
        return
    with code_check(request, user_id, settings) as master:
        second_step.confirm_if_enabled(
            users, repo, user_id, code=code, master_key=master, now=datetime.now(UTC)
        )
