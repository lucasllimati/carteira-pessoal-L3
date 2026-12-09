"""Passkeys (WebAuthn) e os desafios de uso único do cadastro e do login (ADR 0021).

Toda leitura ou mudança de uma passkey filtra por `user_id`; a única busca sem a pessoa é
a do login, pelo `credential_id` (único no banco), que devolve a dona para a sessão.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import PasskeyChallengeRow, PasskeyRow


@dataclass(frozen=True, slots=True)
class TakenChallenge:
    challenge: bytes
    user_id: uuid.UUID | None


class PasskeyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # --- credenciais -------------------------------------------------------------------

    def list_for(self, user_id: uuid.UUID) -> Sequence[PasskeyRow]:
        return self._session.scalars(
            select(PasskeyRow)
            .where(PasskeyRow.user_id == user_id)
            .order_by(PasskeyRow.created_at, PasskeyRow.id)
        ).all()

    def count_for(self, user_id: uuid.UUID) -> int:
        return (
            self._session.scalar(
                select(func.count()).select_from(PasskeyRow).where(PasskeyRow.user_id == user_id)
            )
            or 0
        )

    def get(self, user_id: uuid.UUID, passkey_id: uuid.UUID) -> PasskeyRow | None:
        return self._session.scalar(
            select(PasskeyRow).where(PasskeyRow.id == passkey_id, PasskeyRow.user_id == user_id)
        )

    def by_credential_id(self, credential_id: bytes) -> PasskeyRow | None:
        """Só para o login: a credencial apresentada diz de quem é a conta."""
        return self._session.scalar(
            select(PasskeyRow).where(PasskeyRow.credential_id == credential_id)
        )

    def add(
        self,
        user_id: uuid.UUID,
        *,
        credential_id: bytes,
        public_key: bytes,
        sign_count: int,
        name: str,
        backed_up: bool,
    ) -> PasskeyRow | None:
        """Grava a credencial; `None` se o `credential_id` já existe (de qualquer pessoa)."""
        return self._session.execute(
            insert(PasskeyRow)
            .values(
                id=uuid.uuid4(),
                user_id=user_id,
                credential_id=credential_id,
                public_key=public_key,
                sign_count=sign_count,
                name=name,
                backed_up=backed_up,
            )
            .on_conflict_do_nothing(index_elements=["credential_id"])
            .returning(PasskeyRow)
        ).scalar_one_or_none()

    def rename(self, user_id: uuid.UUID, passkey_id: uuid.UUID, name: str) -> bool:
        result = self._session.execute(
            update(PasskeyRow)
            .where(PasskeyRow.id == passkey_id, PasskeyRow.user_id == user_id)
            .values(name=name)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def remove(self, user_id: uuid.UUID, passkey_id: uuid.UUID) -> bool:
        result = self._session.execute(
            delete(PasskeyRow).where(PasskeyRow.id == passkey_id, PasskeyRow.user_id == user_id)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def record_use(
        self, passkey_id: uuid.UUID, *, seen: int, new_count: int, backed_up: bool, at: datetime
    ) -> bool:
        """Grava o contador novo só se ninguém usou a passkey desde a leitura (atômico):
        duas assinaturas com o mesmo contador em paralelo não passam as duas."""
        result = self._session.execute(
            update(PasskeyRow)
            .where(PasskeyRow.id == passkey_id, PasskeyRow.sign_count == seen)
            .values(sign_count=new_count, backed_up=backed_up, last_used_at=at)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    # --- desafios ----------------------------------------------------------------------

    def add_challenge(
        self,
        token_hash: str,
        *,
        purpose: str,
        user_id: uuid.UUID | None,
        challenge: bytes,
        expires_at: datetime,
    ) -> None:
        self._session.add(
            PasskeyChallengeRow(
                token_hash=token_hash,
                purpose=purpose,
                user_id=user_id,
                challenge=challenge,
                expires_at=expires_at,
            )
        )

    def take_challenge(
        self, token_hash: str, *, purpose: str, now: datetime
    ) -> TakenChallenge | None:
        """Consome o desafio num só comando (apaga e devolve): vale uma vez, mesmo com
        pedidos em paralelo. Vencido ou de outro propósito: `None` (e o vencido some)."""
        row = self._session.execute(
            delete(PasskeyChallengeRow)
            .where(PasskeyChallengeRow.token_hash == token_hash)
            .returning(
                PasskeyChallengeRow.challenge,
                PasskeyChallengeRow.user_id,
                PasskeyChallengeRow.purpose,
                PasskeyChallengeRow.expires_at,
            )
        ).one_or_none()
        if row is None or row.purpose != purpose or row.expires_at <= now:
            return None
        return TakenChallenge(challenge=row.challenge, user_id=row.user_id)

    def remove_all_for(self, user_id: uuid.UUID) -> None:
        """Apaga as passkeys e os desafios da pessoa (senha trocada ou redefinida)."""
        self._session.execute(delete(PasskeyRow).where(PasskeyRow.user_id == user_id))
        self.remove_challenges_for(user_id)

    def remove_challenges_for(self, user_id: uuid.UUID) -> None:
        self._session.execute(
            delete(PasskeyChallengeRow).where(PasskeyChallengeRow.user_id == user_id)
        )

    def remove_expired_challenges(self, now: datetime) -> int:
        gone = self._session.execute(
            delete(PasskeyChallengeRow).where(PasskeyChallengeRow.expires_at <= now)
        )
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult
