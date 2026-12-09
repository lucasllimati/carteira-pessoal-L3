"""Troca de senha (logado) e redefinição por link de uso único (ADR 0010).

Sem e-mail: quem administra o servidor gera o link (`python -m carteira.admin reset-link`)
e o entrega à pessoa. O link leva um token de 256 bits; o banco guarda só o SHA-256 dele.
A chave de dados da pessoa não depende da senha (ADR 0008), então nada cifrado se perde.

Senha nova, troca ou redefinição, derruba tudo o que dava acesso com a antiga: as
sessões, os desafios do 2FA já abertos, os links de redefinição pendentes e as passkeys
(que entram sem senha; ADR 0021).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.repositories import (
    PasswordResetRepository,
    SessionRepository,
    TwoFactorRepository,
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


@dataclass(frozen=True, slots=True)
class Access:
    """Tudo o que dá acesso à conta: senha, sessões, desafios do 2FA, links e passkeys."""

    users: UserRepository
    sessions: SessionRepository
    challenges: TwoFactorRepository
    resets: PasswordResetRepository
    passkeys: PasskeyRepository


def _end_access(access: Access, user_id: uuid.UUID) -> None:
    access.sessions.remove_all(user_id)
    access.challenges.remove_challenges_for(user_id)
    access.resets.remove_for(user_id)
    # A passkey entra sem a senha: com a senha trocada, quem cadastrou uma às escondidas
    # perderia só a senha. Saem as passkeys e os desafios abertos (ADR 0021).
    access.passkeys.remove_all_for(user_id)


def check_new_password(new_password: str) -> None:
    """Política da senha nova, sem tocar no banco: a rota confere isto **antes** da senha
    atual, para senha fraca não gastar o limitador de reautenticação."""
    validate_password(new_password)


def change_password(
    access: Access,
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
    account.verify_current_password(access.users, user_id, current_password)
    check_new_password(new_password)
    user = access.users.get(user_id)
    if user is None:  # pragma: no cover - a sessão garante a pessoa
        raise account.WrongPasswordError("Senha incorreta.")
    if verify_password(user.password_hash, new_password):
        raise SamePasswordError("A senha nova precisa ser diferente da atual.")
    access.users.set_password_hash(user_id, hash_password(new_password))
    _end_access(access, user_id)
    return auth.start_session_at(access.sessions, user_id, now)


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


def reset_password(access: Access, *, token: str, new_password: str, now: datetime) -> uuid.UUID:
    """Troca a senha com o link e derruba todo acesso anterior. Devolve a pessoa.

    A senha é validada **antes** de gastar o link: uma senha fraca não queima o token.
    O 2FA continua ligado; a pessoa entra de novo com a senha nova (e o código).
    """
    check_new_password(new_password)
    user_id = access.resets.consume(hash_token(token), now)
    if user_id is None:
        raise InvalidResetLinkError(
            "Link inválido ou vencido. Peça um novo a quem administra o app."
        )
    access.users.set_password_hash(user_id, hash_password(new_password))
    _end_access(access, user_id)
    return user_id
