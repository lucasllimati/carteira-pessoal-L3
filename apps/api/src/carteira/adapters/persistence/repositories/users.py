"""Pessoas, sessões, redefinição de senha, convites, duas etapas e auditoria."""

import uuid
from collections.abc import Iterator, Sequence
from datetime import datetime

from sqlalchemy import (
    and_,
    delete,
    func,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import (
    AuditEventRow,
    InviteRow,
    LoginChallengeRow,
    PasswordResetTokenRow,
    PortfolioRow,
    RecoveryCodeRow,
    SessionRow,
    UserRow,
    UserTotpRow,
)

MAIN_PORTFOLIO_NAME = "Carteira principal"


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_email(self, email: str) -> UserRow | None:
        return self._session.scalar(select(UserRow).where(UserRow.email == email))

    def get(self, user_id: uuid.UUID) -> UserRow | None:
        return self._session.get(UserRow, user_id)

    def add(self, email: str, password_hash: str) -> UserRow | None:
        """Cria a conta já com a "Carteira principal"; None se o e-mail já existir.

        A principal nasce junto (mesmo savepoint): ninguém existe sem ela, que é a
        carteira padrão dos pedidos e a do imposto (ADR 0009).
        """
        row = UserRow(email=email, password_hash=password_hash)
        try:
            with self._session.begin_nested():
                self._session.add(row)
                self._session.flush()
                self._session.add(
                    PortfolioRow(user_id=row.id, name=MAIN_PORTFOLIO_NAME, is_main=True)
                )
                self._session.flush()
        except IntegrityError:
            return None
        return row

    def ensure_data_key(self, user_id: uuid.UUID, new_key: bytes) -> bytes:
        """Chave de dados embrulhada da pessoa; grava `new_key` só se ainda não houver.

        `UPDATE ... WHERE data_key IS NULL` e releitura: duas requisições ao mesmo tempo
        acabam usando a mesma chave. A releitura é `FOR SHARE` até o fim da transação: a
        troca da chave mestra (`FOR UPDATE`) espera os pedidos em andamento, e os que
        chegam depois leem a chave nova (e falham fechados se a API ainda tem a antiga).
        """
        self._session.execute(
            update(UserRow)
            .where(UserRow.id == user_id, UserRow.data_key.is_(None))
            .values(data_key=new_key)
        )
        key = self._session.scalar(
            select(UserRow.data_key).where(UserRow.id == user_id).with_for_update(read=True)
        )
        if key is None:  # pragma: no cover - a linha da pessoa sempre existe aqui
            raise LookupError("user")
        return key

    def set_password_hash(self, user_id: uuid.UUID, password_hash: str) -> None:
        self._session.execute(
            update(UserRow).where(UserRow.id == user_id).values(password_hash=password_hash)
        )

    def count(self) -> int:
        return self._session.scalar(select(func.count()).select_from(UserRow)) or 0

    def delete(self, user_id: uuid.UUID) -> None:
        """Apaga a conta; o `ON DELETE CASCADE` leva sessões, importações e lançamentos."""
        self._session.execute(delete(UserRow).where(UserRow.id == user_id))


class SessionRepository:
    def __init__(self, session: Session, *, device: str | None = None) -> None:
        self._session = session
        self._device = device  # rótulo do aparelho das sessões que este pedido abrir

    def add(self, user_id: uuid.UUID, token_hash: str, expires_at: datetime) -> None:
        self._session.add(
            SessionRow(
                token_hash=token_hash, user_id=user_id, expires_at=expires_at, device=self._device
            )
        )
        self._session.flush()

    def find(self, token_hash: str, now: datetime) -> SessionRow | None:
        return self._session.scalar(
            select(SessionRow).where(
                SessionRow.token_hash == token_hash, SessionRow.expires_at > now
            )
        )

    def touch(
        self, token_hash: str, *, now: datetime, unseen_since: datetime, expires_at: datetime
    ) -> None:
        """Anota o uso e renova o prazo, só se ninguém anotou depois de `unseen_since`
        (pedidos simultâneos) e se a sessão ainda vale (uma encerrada nunca volta)."""
        self._session.execute(
            update(SessionRow)
            .where(
                SessionRow.token_hash == token_hash,
                SessionRow.last_seen_at <= unseen_since,
                SessionRow.expires_at > now,
            )
            .values(last_seen_at=now, expires_at=expires_at)
        )

    def remove(self, token_hash: str) -> None:
        self._session.execute(delete(SessionRow).where(SessionRow.token_hash == token_hash))

    def remove_expired(self, now: datetime) -> int:
        gone = self._session.execute(delete(SessionRow).where(SessionRow.expires_at <= now))
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def list_active(self, user_id: uuid.UUID, now: datetime) -> Sequence[SessionRow]:
        return self._session.scalars(
            select(SessionRow)
            .where(SessionRow.user_id == user_id, SessionRow.expires_at > now)
            .order_by(SessionRow.last_seen_at.desc(), SessionRow.id)
        ).all()

    def remove_one(self, user_id: uuid.UUID, session_id: uuid.UUID, *, keep_hash: str) -> bool:
        """Encerra uma sessão da pessoa, menos a atual. `False`: não existe (ou é de outra)."""
        removed = self._session.scalar(
            delete(SessionRow)
            .where(
                SessionRow.user_id == user_id,
                SessionRow.id == session_id,
                SessionRow.token_hash != keep_hash,
            )
            .returning(SessionRow.id)
        )
        return removed is not None

    def remove_all(self, user_id: uuid.UUID) -> int:
        """Encerra todas as sessões da pessoa (redefinição de senha). Devolve quantas."""
        removed = self._session.scalars(
            delete(SessionRow).where(SessionRow.user_id == user_id).returning(SessionRow.user_id)
        ).all()
        return len(removed)

    def remove_all_except(self, user_id: uuid.UUID, keep_token_hash: str) -> int:
        """Encerra as outras sessões do usuário. Devolve quantas existiam."""
        removed = self._session.scalars(
            delete(SessionRow)
            .where(SessionRow.user_id == user_id, SessionRow.token_hash != keep_token_hash)
            .returning(SessionRow.token_hash)
        ).all()
        return len(removed)


class PasswordResetRepository:
    """Links de redefinição de senha (só o SHA-256 do token; uso único)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def replace(self, user_id: uuid.UUID, token_hash: str, expires_at: datetime) -> None:
        """Grava o link novo e apaga os anteriores da pessoa: só o último vale."""
        self._session.execute(
            delete(PasswordResetTokenRow).where(PasswordResetTokenRow.user_id == user_id)
        )
        self._session.add(
            PasswordResetTokenRow(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
        )
        self._session.flush()

    def remove_expired(self, now: datetime) -> int:
        """Apaga os links vencidos ou já usados (o token em si nunca foi gravado)."""
        gone = self._session.execute(
            delete(PasswordResetTokenRow).where(
                (PasswordResetTokenRow.expires_at <= now)
                | PasswordResetTokenRow.used_at.is_not(None)
            )
        )
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def remove_for(self, user_id: uuid.UUID) -> None:
        """Cancela os links pendentes da pessoa (ela trocou a senha logada)."""
        self._session.execute(
            delete(PasswordResetTokenRow).where(PasswordResetTokenRow.user_id == user_id)
        )

    def consume(self, token_hash: str, now: datetime) -> uuid.UUID | None:
        """Marca o link como usado e devolve a pessoa; None se não existe, venceu ou já foi
        usado. Um `UPDATE ... RETURNING` só: dois pedidos ao mesmo tempo não usam o mesmo."""
        return self._session.scalar(
            update(PasswordResetTokenRow)
            .where(
                PasswordResetTokenRow.token_hash == token_hash,
                PasswordResetTokenRow.used_at.is_(None),
                PasswordResetTokenRow.expires_at > now,
            )
            .values(used_at=now)
            .returning(PasswordResetTokenRow.user_id)
        )


class InviteRepository:
    """Convites de cadastro (só o SHA-256 do token; uso único)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, token_hash: str, expires_at: datetime) -> None:
        self._session.add(InviteRow(token_hash=token_hash, expires_at=expires_at))
        self._session.flush()

    def consume(self, token_hash: str, now: datetime) -> bool:
        """Gasta o convite; False se não existe, venceu ou já foi usado. Um `UPDATE ...
        RETURNING` só: dois cadastros ao mesmo tempo não usam o mesmo convite."""
        used = self._session.scalar(
            update(InviteRow)
            .where(
                InviteRow.token_hash == token_hash,
                InviteRow.used_at.is_(None),
                InviteRow.expires_at > now,
            )
            .values(used_at=now)
            .returning(InviteRow.token_hash)
        )
        return used is not None

    def remove_old(self, before: datetime) -> int:
        """Apaga convites usados ou vencidos há tempo (`before` = limite de idade)."""
        gone = self._session.execute(
            delete(InviteRow).where(
                (InviteRow.expires_at <= before) | (InviteRow.used_at <= before)
            )
        )
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def list_all(self) -> Sequence[InviteRow]:
        """Todos os convites, do mais novo ao mais antigo (só hash, datas e uso)."""
        return self._session.scalars(select(InviteRow).order_by(InviteRow.created_at.desc())).all()

    def revoke(self, prefix: str) -> int:
        """Apaga o convite ainda não usado cujo hash começa com `prefix`. Prefixo curto ou
        que case com mais de um não apaga nada (devolve 0 ou o excesso, sem mexer)."""
        like = InviteRow.token_hash.startswith(prefix, autoescape=True)
        pending = InviteRow.used_at.is_(None)
        matches = self._session.scalars(select(InviteRow.token_hash).where(like, pending)).all()
        if len(matches) != 1:
            return len(matches) if len(matches) > 1 else 0
        gone = self._session.execute(
            delete(InviteRow).where(InviteRow.token_hash == matches[0], pending)
        )
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult


class AuditRepository:
    """Registro do que mudou na conta (ação + resumo curto, sem valores)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def record(self, user_id: uuid.UUID, action: str, detail: str) -> None:
        self._session.add(AuditEventRow(user_id=user_id, action=action, detail=detail[:200]))

    def count_since(
        self, user_id: uuid.UUID, action: str, since: datetime, *, detail: str | None = None
    ) -> int:
        """Quantas vezes a ação aconteceu desde `since` (índice user_id + created_at);
        com `detail`, só as com exatamente esse resumo."""
        wanted = [] if detail is None else [AuditEventRow.detail == detail[:200]]
        return (
            self._session.scalar(
                select(func.count())
                .select_from(AuditEventRow)
                .where(
                    AuditEventRow.user_id == user_id,
                    AuditEventRow.created_at >= since,
                    AuditEventRow.action == action,
                    *wanted,
                )
            )
            or 0
        )

    def recent(self, user_id: uuid.UUID, limit: int = 50) -> Sequence[AuditEventRow]:
        """Os `limit` mais recentes primeiro (tela de atividade)."""
        return self._session.scalars(
            select(AuditEventRow)
            .where(AuditEventRow.user_id == user_id)
            .order_by(AuditEventRow.created_at.desc(), AuditEventRow.id)
            .limit(limit)
        ).all()

    def iter_all(self, user_id: uuid.UUID, page_size: int = 1000) -> Iterator[AuditEventRow]:
        """Todos os eventos da pessoa, mais recentes primeiro, em páginas de `page_size`
        (keyset por `created_at`, `id`, pelo índice `user_id` + `created_at`): a
        exportação nunca pede a tabela inteira numa consulta só."""
        last: tuple[datetime, uuid.UUID] | None = None
        while True:
            query = select(AuditEventRow).where(AuditEventRow.user_id == user_id)
            if last is not None:
                query = query.where(
                    or_(
                        AuditEventRow.created_at < last[0],
                        and_(AuditEventRow.created_at == last[0], AuditEventRow.id > last[1]),
                    )
                )
            page = self._session.scalars(
                query.order_by(AuditEventRow.created_at.desc(), AuditEventRow.id).limit(page_size)
            ).all()
            yield from page
            if len(page) < page_size:
                return
            last = (page[-1].created_at, page[-1].id)

    def remove_older_than(self, cutoff: datetime) -> int:
        """Retenção (D3): apaga os eventos de antes de `cutoff`, de todas as pessoas."""
        gone = self._session.execute(delete(AuditEventRow).where(AuditEventRow.created_at < cutoff))
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult


class TwoFactorRepository:
    """Verificação em duas etapas: segredo cifrado, códigos de recuperação (hash) e o
    desafio da segunda etapa do login. Sempre por `user_id` ou pelo hash do desafio."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: uuid.UUID) -> UserTotpRow | None:
        return self._session.get(UserTotpRow, user_id)

    def save_pending(self, user_id: uuid.UUID, secret: bytes) -> None:
        """Novo segredo ainda não ligado (troca o pendente; nunca o ligado)."""
        statement = insert(UserTotpRow).values(user_id=user_id, secret=secret)
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    "secret": statement.excluded.secret,
                    "last_step": None,
                    "updated_at": func.now(),
                },
                where=UserTotpRow.enabled_at.is_(None),
            )
        )

    def enable(self, user_id: uuid.UUID, at: datetime, step: int, *, secret: bytes) -> bool:
        """Liga só se ainda estiver pendente e com o mesmo segredo conferido (atômico)."""
        result = self._session.execute(
            update(UserTotpRow)
            .where(
                UserTotpRow.user_id == user_id,
                UserTotpRow.enabled_at.is_(None),
                UserTotpRow.secret == secret,
            )
            .values(enabled_at=at, last_step=step)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def lock_user(self, user_id: uuid.UUID) -> None:
        """Serializa a segunda etapa da mesma pessoa até o fim da transação.

        Chave própria (hash de "2fa:" + id), separada do lock do ledger: um login não
        espera uma importação.
        """
        self._session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(f"2fa:{user_id}", 0)))
        )

    def use_step(self, user_id: uuid.UUID, step: int) -> bool:
        """Grava o passo aceito se for posterior ao último (atômico: sem reuso em corrida)."""
        result = self._session.execute(
            update(UserTotpRow)
            .where(
                UserTotpRow.user_id == user_id,
                (UserTotpRow.last_step.is_(None)) | (UserTotpRow.last_step < step),
            )
            .values(last_step=step)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def remove(self, user_id: uuid.UUID) -> None:
        self._session.execute(delete(UserTotpRow).where(UserTotpRow.user_id == user_id))
        self._session.execute(delete(RecoveryCodeRow).where(RecoveryCodeRow.user_id == user_id))

    def replace_recovery_codes(self, user_id: uuid.UUID, hashes: Sequence[str]) -> None:
        self._session.execute(delete(RecoveryCodeRow).where(RecoveryCodeRow.user_id == user_id))
        self._session.add_all(RecoveryCodeRow(user_id=user_id, code_hash=h) for h in hashes)

    def use_recovery_code(self, user_id: uuid.UUID, code_hash: str, now: datetime) -> bool:
        """Marca o código como usado se ele existe e ainda não foi usado (atômico)."""
        result = self._session.execute(
            update(RecoveryCodeRow)
            .where(
                RecoveryCodeRow.user_id == user_id,
                RecoveryCodeRow.code_hash == code_hash,
                RecoveryCodeRow.used_at.is_(None),
            )
            .values(used_at=now)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult

    def unused_recovery_codes(self, user_id: uuid.UUID) -> int:
        return (
            self._session.scalar(
                select(func.count())
                .select_from(RecoveryCodeRow)
                .where(RecoveryCodeRow.user_id == user_id, RecoveryCodeRow.used_at.is_(None))
            )
            or 0
        )

    def add_challenge(self, token_hash: str, user_id: uuid.UUID, expires_at: datetime) -> None:
        self._session.add(
            LoginChallengeRow(token_hash=token_hash, user_id=user_id, expires_at=expires_at)
        )

    def reserve_attempt(
        self, token_hash: str, now: datetime, max_attempts: int
    ) -> tuple[uuid.UUID, int] | None:
        """Gasta uma tentativa **antes** de conferir o código, num só comando.

        Devolve (pessoa, tentativas já gastas) ou `None` se o desafio venceu, não existe
        ou já usou todas: pedidos em paralelo nunca passam de `max_attempts`.
        """
        row = self._session.execute(
            update(LoginChallengeRow)
            .where(
                LoginChallengeRow.token_hash == token_hash,
                LoginChallengeRow.expires_at > now,
                LoginChallengeRow.attempts < max_attempts,
            )
            .values(attempts=LoginChallengeRow.attempts + 1)
            .returning(LoginChallengeRow.user_id, LoginChallengeRow.attempts)
        ).one_or_none()
        return (row.user_id, row.attempts) if row else None

    def remove_challenge(self, token_hash: str) -> None:
        self._session.execute(
            delete(LoginChallengeRow).where(LoginChallengeRow.token_hash == token_hash)
        )

    def remove_challenges_for(self, user_id: uuid.UUID) -> None:
        """Derruba os desafios pendentes da pessoa (troca ou redefinição de senha): quem
        acertou a senha antiga não termina o login com o código."""
        self._session.execute(delete(LoginChallengeRow).where(LoginChallengeRow.user_id == user_id))

    def remove_expired_challenges(self, now: datetime) -> int:
        gone = self._session.execute(
            delete(LoginChallengeRow).where(LoginChallengeRow.expires_at <= now)
        )
        return int(gone.rowcount)  # type: ignore[attr-defined]  # CursorResult
