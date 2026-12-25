"""Cookies da sessão e dos desafios do 2FA e da passkey (HttpOnly; Secure fora do local
ou atrás de https).

Ficam fora das rotas para a troca de senha (`/account`) e o login (`/auth`) gravarem o
cookie do mesmo jeito, sem uma rota importar a outra.
"""

from fastapi import Request, Response

from carteira.api.deps import SESSION_COOKIE
from carteira.application import auth, passkeys
from carteira.application import two_factor as second_step
from carteira.core.config import Settings

CHALLENGE_COOKIE = "carteira_2fa"


def _secure(request: Request, settings: Settings) -> bool:
    # Local roda em http; atrás de proxy https (Cloudflare) ou fora do local, só https.
    behind_https = request.headers.get("x-forwarded-proto", "").lower() == "https"
    return settings.is_protected_env or behind_https


def set_session_cookie(
    request: Request, response: Response, token: str, settings: Settings
) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        # O prazo de verdade está no banco (14 dias sem uso); o cookie só não some antes.
        max_age=int(auth.SESSION_MAX_AGE.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=_secure(request, settings),
        path="/",
    )


def set_challenge_cookie(
    request: Request, response: Response, token: str, settings: Settings
) -> None:
    response.set_cookie(
        CHALLENGE_COOKIE,
        token,
        max_age=int(second_step.CHALLENGE_TTL.total_seconds()),
        httponly=True,
        samesite="strict",
        secure=_secure(request, settings),
        path="/",
    )


PASSKEY_COOKIE = "carteira_passkey"


def set_passkey_cookie(
    request: Request, response: Response, token: str, settings: Settings
) -> None:
    """Liga o desafio da passkey (cadastro ou login) a este navegador por 5 minutos."""
    response.set_cookie(
        PASSKEY_COOKIE,
        token,
        max_age=int(passkeys.CHALLENGE_TTL.total_seconds()),
        httponly=True,
        samesite="strict",
        secure=_secure(request, settings),
        path="/",
    )
