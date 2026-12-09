"""Passkeys (WebAuthn): cadastro com reautenticação, lista, nome, remoção e login (ADR 0022).

- **Desafio:** aleatório (32 bytes), guardado no servidor por 5 minutos e ligado ao
  navegador por um cookie HttpOnly (o banco guarda só o SHA-256 do token do cookie). Vale
  uma vez: é apagado ao ser lido, dê certo ou não.
- **Cadastro:** só logado e depois da senha (e do código, com o 2FA ligado), que a rota
  confere antes de abrir o desafio. Pede verificação do usuário (biometria ou PIN) e uma
  credencial descoberta (o login dispensa o e-mail). A mesma credencial nunca vale para
  duas pessoas (`credential_id` único).
- **Login:** a credencial apresentada diz de quem é a conta; o `userHandle` tem de bater
  com a dona. Exige verificação do usuário, então vale como fator forte: abre a sessão
  mesmo com o 2FA ligado. O contador de assinaturas tem de subir (senão, possível cópia:
  recusa e registra na auditoria).
- **Nada disso troca a senha:** ela continua valendo como alternativa.
"""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import parse_authentication_credential_json
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AttestationConveyancePreference,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from carteira.adapters.persistence.models import PasskeyRow
from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.repositories import AuditRepository, SessionRepository
from carteira.application.auth import start_session_at
from carteira.application.holdings import looks_like_account
from carteira.core.security import hash_token, new_session_token
from carteira.domain.errors import DomainError

CHALLENGE_TTL = timedelta(minutes=5)
# O navegador desiste antes do desafio vencer.
CEREMONY_TIMEOUT_MS = 120_000
MAX_PASSKEYS = 10
MAX_NAME = 60
# WebAuthn: o id da credencial tem no máximo 1023 bytes; uma chave pública COSE (EC2,
# RSA-2048 ou Ed25519) cabe folgada em 1 KB.
MAX_CREDENTIAL_ID = 1023
MAX_PUBLIC_KEY = 2048
REGISTER = "register"
LOGIN = "login"


class PasskeyError(DomainError):
    """Base dos erros de passkey."""


class InvalidPasskeyError(PasskeyError):
    """Resposta do autenticador inválida, desafio vencido ou usado, ou credencial alheia."""


class PasskeyLimitError(PasskeyError):
    """Já há passkeys demais na conta."""


class InvalidPasskeyNameError(PasskeyError):
    """Nome vazio, longo ou com cara de número de conta."""


class PasskeyNotFoundError(PasskeyError):
    """A passkey não é da pessoa (ou não existe)."""


@dataclass(frozen=True, slots=True)
class RelyingParty:
    rp_id: str
    name: str
    origins: list[str]


@dataclass(frozen=True, slots=True)
class Ceremony:
    token: str  # vai no cookie HttpOnly
    options_json: str  # `publicKey` para o navegador


@dataclass(frozen=True, slots=True)
class LoginResult:
    user_id: uuid.UUID
    session_token: str


def _user_handle(user_id: uuid.UUID) -> bytes:
    """O `user.id` do WebAuthn: os 16 bytes do id interno (sem e-mail nem outro dado)."""
    return user_id.bytes


def clean_name(raw: str) -> str:
    name = " ".join("".join(c for c in raw if c.isprintable()).split())
    if not name:
        raise InvalidPasskeyNameError("Dê um nome à passkey (por exemplo, o aparelho).")
    if len(name) > MAX_NAME:
        raise InvalidPasskeyNameError(f"Nome da passkey: até {MAX_NAME} caracteres.")
    if looks_like_account(name):
        raise InvalidPasskeyNameError("O nome não pode ter número de conta, cartão ou CPF.")
    return name


def _open(
    repo: PasskeyRepository,
    *,
    purpose: str,
    user_id: uuid.UUID | None,
    challenge: bytes,
    now: datetime,
) -> str:
    token = new_session_token()
    repo.remove_expired_challenges(now)
    repo.add_challenge(
        hash_token(token),
        purpose=purpose,
        user_id=user_id,
        challenge=challenge,
        expires_at=now + CHALLENGE_TTL,
    )
    return token


def start_registration(
    repo: PasskeyRepository,
    rp: RelyingParty,
    *,
    user_id: uuid.UUID,
    email: str,
    now: datetime,
) -> Ceremony:
    """Opções do cadastro (a rota já conferiu a senha e o código)."""
    existing = repo.list_for(user_id)
    if len(existing) >= MAX_PASSKEYS:
        raise PasskeyLimitError(f"Limite de {MAX_PASSKEYS} passkeys. Remova uma antes.")
    challenge = secrets.token_bytes(32)
    options = generate_registration_options(
        rp_id=rp.rp_id,
        rp_name=rp.name,
        user_id=_user_handle(user_id),
        user_name=email,
        user_display_name=email,
        challenge=challenge,
        timeout=CEREMONY_TIMEOUT_MS,
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=p.credential_id) for p in existing],
    )
    token = _open(repo, purpose=REGISTER, user_id=user_id, challenge=challenge, now=now)
    return Ceremony(token=token, options_json=options_to_json(options))


def finish_registration(
    repo: PasskeyRepository,
    rp: RelyingParty,
    *,
    user_id: uuid.UUID,
    token: str,
    credential: dict[str, Any],
    name: str,
    now: datetime,
) -> PasskeyRow:
    clean = clean_name(name)
    taken = repo.take_challenge(hash_token(token), purpose=REGISTER, now=now)
    # O desafio tem de ser desta pessoa: um token aberto na conta de outra não serve.
    if taken is None or taken.user_id != user_id:
        raise InvalidPasskeyError("O tempo para cadastrar acabou. Comece de novo.")
    if repo.count_for(user_id) >= MAX_PASSKEYS:
        raise PasskeyLimitError(f"Limite de {MAX_PASSKEYS} passkeys. Remova uma antes.")
    try:
        verified = verify_registration_response(
            credential=credential,
            expected_challenge=taken.challenge,
            expected_rp_id=rp.rp_id,
            expected_origin=rp.origins,
            require_user_verification=True,
        )
    except (WebAuthnException, ValueError, TypeError, KeyError) as exc:
        raise InvalidPasskeyError("O aparelho não confirmou a passkey. Tente de novo.") from exc
    too_big = len(verified.credential_id) > MAX_CREDENTIAL_ID
    if too_big or len(verified.credential_public_key) > MAX_PUBLIC_KEY:
        raise InvalidPasskeyError("O aparelho não confirmou a passkey. Tente de novo.")
    row = repo.add(
        user_id,
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=verified.sign_count,
        name=clean,
        backed_up=verified.credential_backed_up,
    )
    if row is None:
        # Já cadastrada (nesta ou noutra conta): a mensagem não diz qual.
        raise InvalidPasskeyError("Esta passkey já está cadastrada.")
    return row


def rename(repo: PasskeyRepository, user_id: uuid.UUID, passkey_id: uuid.UUID, name: str) -> None:
    clean = clean_name(name)
    if not repo.rename(user_id, passkey_id, clean):
        raise PasskeyNotFoundError("Passkey não encontrada.")


def remove(repo: PasskeyRepository, user_id: uuid.UUID, passkey_id: uuid.UUID) -> str:
    row = repo.get(user_id, passkey_id)
    if row is None or not repo.remove(user_id, passkey_id):
        raise PasskeyNotFoundError("Passkey não encontrada.")
    return row.name


def start_login(repo: PasskeyRepository, rp: RelyingParty, *, now: datetime) -> Ceremony:
    """Opções do login sem e-mail: o navegador oferece as passkeys deste site."""
    challenge = secrets.token_bytes(32)
    options = generate_authentication_options(
        rp_id=rp.rp_id,
        challenge=challenge,
        timeout=CEREMONY_TIMEOUT_MS,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    token = _open(repo, purpose=LOGIN, user_id=None, challenge=challenge, now=now)
    return Ceremony(token=token, options_json=options_to_json(options))


def finish_login(
    repo: PasskeyRepository,
    sessions: SessionRepository,
    audit: AuditRepository,
    rp: RelyingParty,
    *,
    token: str,
    credential: dict[str, Any],
    now: datetime,
) -> LoginResult:
    """Confere a assinatura e abre a sessão. Erro: mensagem única (não diz o motivo)."""
    refused = InvalidPasskeyError("Não foi possível entrar com a passkey. Tente de novo.")
    taken = repo.take_challenge(hash_token(token), purpose=LOGIN, now=now)
    if taken is None:
        raise InvalidPasskeyError("O tempo para entrar acabou. Tente de novo.")
    try:
        parsed = parse_authentication_credential_json(credential)
    except (WebAuthnException, ValueError, TypeError, KeyError) as exc:
        raise refused from exc
    # Login sem lista de credenciais: o aparelho sempre manda o `userHandle`.
    handle = parsed.response.user_handle
    if len(parsed.raw_id) > MAX_CREDENTIAL_ID or handle is None:
        raise refused
    stored = repo.by_credential_id(parsed.raw_id)
    if stored is None:
        raise refused
    try:
        # Contador 0 aqui: a conferência do contador é feita abaixo, depois da assinatura,
        # para só registrar na auditoria quando a assinatura é verdadeira (quem só sabe o
        # id da credencial não enche a atividade da dona com eventos falsos).
        verified = verify_authentication_response(
            credential=parsed,
            expected_challenge=taken.challenge,
            expected_rp_id=rp.rp_id,
            expected_origin=rp.origins,
            credential_public_key=stored.public_key,
            credential_current_sign_count=0,
            require_user_verification=True,
        )
    except (WebAuthnException, ValueError, TypeError, KeyError) as exc:
        raise refused from exc
    if handle != _user_handle(stored.user_id):
        # Assinatura verdadeira de uma credencial apresentada como de outra conta: recusa
        # e avisa a dona.
        audit.record(stored.user_id, "passkey.refused", f"Passkey recusada: {stored.name}")
        raise refused
    new_count = verified.new_sign_count
    counting = new_count > 0 or stored.sign_count > 0
    if counting and new_count <= stored.sign_count:
        audit.record(
            stored.user_id,
            "passkey.cloned",
            f"Contador da passkey não subiu (possível cópia): {stored.name}",
        )
        raise refused
    if not repo.record_use(
        stored.id,
        seen=stored.sign_count,
        new_count=new_count,
        backed_up=verified.credential_backed_up,
        at=now,
    ):
        raise refused  # outra entrada com a mesma passkey no mesmo instante
    audit.record(stored.user_id, "passkey.login", f"Entrada com a passkey {stored.name}")
    return LoginResult(stored.user_id, start_session_at(sessions, stored.user_id, now))
