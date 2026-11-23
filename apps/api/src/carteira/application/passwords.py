"""Troca de senha (logado) e redefinição por link de uso único (ADR 0010).

Sem e-mail: quem administra o servidor gera o link (`python -m carteira.admin reset-link`)
e o entrega à pessoa. O link leva um token de 256 bits; o banco guarda só o SHA-256 dele.
A chave de dados da pessoa não depende da senha (ADR 0008), então nada cifrado se perde.
"""

import uuid
from datetime import datetime, timedelta

from carteira.adapters.persistence.repositories import (
    PasswordResetRepository,
    SessionRepository,
    UserRepository,
)
from carteira.application import account, auth
from carteira.core.security import (
    hash_password,
    hash_token,
    new_session_token,
    validate_password,
    verify_password,
)
from carteira.domain.errors import DomainError

RESET_TTL = timedelta(minutes=30)


class SamePasswordError(DomainError):
    """A senha nova é igual à atual."""


class InvalidResetLinkError(DomainError):
    """Link inexistente, vencido ou já usado (mensagem única para os três)."""


class UnknownAccountError(DomainError):
    """Nenhuma conta com esse e-mail (só no comando do administrador)."""


def change_password(
    users: UserRepository,
    sessions: SessionRepository,
    *,
    user_id: uuid.UUID,
    current_password: str,
    new_password: str,
    now: datetime,
) -> str:
    """Troca a senha e devolve o token de uma sessão **nova** para este aparelho.

    Todas as outras sessões caem, inclusive a do cookie usado no pedido: quem tinha
    copiado esse cookie perde o acesso junto com a senha antiga.
    """
    account.verify_current_password(users, user_id, current_password)
    validate_password(new_password)
    user = users.get(user_id)
    if user is None:  # pragma: no cover - a sessão garante a pessoa
        raise account.WrongPasswordError("Senha incorreta.")
    if verify_password(user.password_hash, new_password):
        raise SamePasswordError("A senha nova precisa ser diferente da atual.")
    users.set_password_hash(user_id, hash_password(new_password))
    sessions.remove_all(user_id)
    return auth.start_session_at(sessions, user_id, now)


def create_reset_token(
    users: UserRepository, resets: PasswordResetRepository, *, email: str, now: datetime
) -> tuple[uuid.UUID, str]:
    """Token de redefinição da conta do e-mail (o anterior deixa de valer). (pessoa, token)"""
    user = users.get_by_email(auth.normalize_email(email))
    if user is None:
        raise UnknownAccountError("Nenhuma conta com esse e-mail.")
    token = new_session_token()
    resets.replace(user.id, hash_token(token), now + RESET_TTL)
    return user.id, token


def reset_password(
    users: UserRepository,
    resets: PasswordResetRepository,
    sessions: SessionRepository,
    *,
    token: str,
    new_password: str,
    now: datetime,
) -> uuid.UUID:
    """Troca a senha com o link e encerra todas as sessões. Devolve a pessoa.

    A senha é validada **antes** de gastar o link: uma senha fraca não queima o token.
    O 2FA continua ligado; a pessoa entra de novo com a senha nova (e o código).
    """
    validate_password(new_password)
    user_id = resets.consume(hash_token(token), now)
    if user_id is None:
        raise InvalidResetLinkError(
            "Link inválido ou vencido. Peça um novo a quem administra o app."
        )
    users.set_password_hash(user_id, hash_password(new_password))
    sessions.remove_all(user_id)
    return user_id
