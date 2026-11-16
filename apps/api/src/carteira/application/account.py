"""Conta e privacidade (LGPD): exportar dados, encerrar outras sessões e apagar a conta."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Final

from carteira.adapters.persistence.repositories import (
    LedgerRepository,
    SessionRepository,
    UserRepository,
)
from carteira.core.security import hash_token, verify_password
from carteira.domain.errors import DomainError

EXPORT_FORMAT: Final = "carteira-export"
EXPORT_VERSION: Final = 1
# Palavra digitada para confirmar a exclusão (evita apagar por clique acidental).
DELETE_CONFIRMATION: Final = "APAGAR"

type JsonValue = str | int | bool | list[JsonValue] | dict[str, JsonValue] | None


def _plain(value: Decimal) -> str:
    """Decimal sem expoente nem zeros à direita ("0E-8" → "0"), como no resto da API."""
    return format(value.normalize(), "f")


class ConfirmationMismatchError(DomainError):
    """A confirmação digitada não é a palavra pedida."""


class WrongPasswordError(DomainError):
    """Senha atual incorreta ao confirmar uma ação sensível."""


def export_data(
    users: UserRepository,
    sessions: SessionRepository,
    ledger: LedgerRepository,
    *,
    user_id: uuid.UUID,
    current_token: str,
    now: datetime,
) -> dict[str, JsonValue]:
    """Tudo o que é do usuário, legível por máquina (LGPD art. 18, V).

    Nunca inclui hash de senha, hash de token de sessão nem `dedupe_key` (interno).
    Valores como string decimal, como no resto da API.
    """
    user = users.get(user_id)
    if user is None:  # pragma: no cover - a sessão já garantiu que a conta existe
        raise DomainError("Conta não encontrada.")
    current_hash = hash_token(current_token)
    return {
        "format": EXPORT_FORMAT,
        "version": EXPORT_VERSION,
        "exported_at": now.isoformat(),
        "account": {"email": user.email, "created_at": user.created_at.isoformat()},
        "sessions": [
            {
                "created_at": row.created_at.isoformat(),
                "expires_at": row.expires_at.isoformat(),
                "current": row.token_hash == current_hash,
            }
            for row in sessions.list_active(user_id, now)
        ],
        "imports": [
            {
                "id": str(row.id),
                "source": row.source,
                "file_name": row.file_name,
                "file_sha256": row.file_sha256,
                "trades_read": row.trades_read,
                "trades_inserted": row.trades_inserted,
                "created_at": row.created_at.isoformat(),
            }
            for row in ledger.list_imports(user_id)
        ],
        "trades": [
            {
                "id": str(row.id),
                "import_id": str(row.import_id) if row.import_id else None,
                "trade_date": row.trade_date.isoformat(),
                "ticker": row.ticker,
                "side": row.side,
                "quantity": _plain(row.quantity),
                "unit_price": _plain(row.unit_price),
                "fees": str(row.fees),
                "currency": row.currency,
                "created_at": row.created_at.isoformat(),
            }
            for row in ledger.list_trade_rows(user_id)
        ],
    }


def verify_current_password(users: UserRepository, user_id: uuid.UUID, password: str) -> None:
    """Senha pedida de novo: só o cookie (que pode ter sido roubado) não basta."""
    user = users.get(user_id)
    if user is None or not verify_password(user.password_hash, password):
        raise WrongPasswordError("Senha incorreta.")


def revoke_other_sessions(
    users: UserRepository,
    sessions: SessionRepository,
    *,
    user_id: uuid.UUID,
    current_token: str,
    password: str,
    now: datetime,
) -> int:
    """Encerra as sessões dos outros aparelhos; a atual continua. Devolve quantas caíram.

    Exige a senha: com só o cookie, um invasor poderia derrubar o dono em loop.
    """
    verify_current_password(users, user_id, password)
    sessions.remove_expired(now)  # a contagem mostra só aparelhos que ainda tinham acesso
    return sessions.remove_all_except(user_id, hash_token(current_token))


def check_delete_confirmation(confirmation: str) -> None:
    if confirmation != DELETE_CONFIRMATION:
        raise ConfirmationMismatchError(f"Digite {DELETE_CONFIRMATION} para confirmar.")


def delete_account(
    users: UserRepository,
    ledger: LedgerRepository,
    *,
    user_id: uuid.UUID,
    password: str,
    confirmation: str,
) -> None:
    """Apaga a conta e tudo o que é dela (LGPD art. 18, VI), após senha e confirmação."""
    check_delete_confirmation(confirmation)
    verify_current_password(users, user_id, password)
    # Espera importações/exclusões em andamento do mesmo usuário (evita FK quebrada → 500).
    ledger.lock_user(user_id)
    users.delete(user_id)
