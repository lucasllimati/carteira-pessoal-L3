"""Avisos no celular (ADR 0038).

- `GET /phone-notices`: a chave pública para o navegador e os aparelhos ligados.
- `PUT /phone-notices/device`: liga este aparelho (ou muda a escolha dos preços) e manda um
  aviso de teste; `delivered` diz se o servidor de push aceitou.
- `DELETE /phone-notices/device/{id}`: desliga; 404 se o aparelho não é desta pessoa.
- `PUT /phone-notices/details`: deixa (ou não) o aviso dizer quem deve e quanto.
- `PUT /phone-notices/dollar`: avisa quando o dólar chegar ao valor ou menos; nulo desliga.
- `GET /phone-notices/latest`: os últimos avisos, para o aparelho escrever o texto.
"""

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from functools import lru_cache
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Request,
    Response,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.models import PhoneNoticeRow
from carteira.adapters.persistence.phones import PhoneRepository
from carteira.adapters.persistence.repositories import AuditRepository, UserRepository
from carteira.adapters.push import WebPushSender
from carteira.api.deps import (
    CurrentUserId,
    DbSession,
    app_settings,
    get_session_factory,
    local_now,
    require_web_client,
)
from carteira.api.routes.finance import Fin
from carteira.application import phone_notices as cases
from carteira.core import web_push
from carteira.core.config import Settings
from carteira.core.crypto import DecryptionError, master_key_ready
from carteira.core.devices import describe

router = APIRouter(
    prefix="/phone-notices", tags=["avisos"], dependencies=[Depends(require_web_client)]
)


@lru_cache(maxsize=2)
def push_sender(hash_key: str) -> cases.Sender:
    return WebPushSender(hash_key)


def _hash_key(settings: Annotated[Settings, Depends(app_settings)]) -> str:
    if not master_key_ready(settings.hash_key):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Os avisos precisam da chave do servidor (APP_MASTER_KEY).",
        )
    return settings.hash_key


HashKey = Annotated[str, Depends(_hash_key)]


def get_push_sender(hash_key: HashKey) -> cases.Sender:
    """Substituível nos testes."""
    return push_sender(hash_key)


def get_login_teller(
    request: Request,
    background: BackgroundTasks,
    settings: Annotated[Settings, Depends(app_settings)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> Callable[[uuid.UUID], None]:
    """Avisa a entrada na conta nos aparelhos dela, depois da resposta: a rede do push não
    atrasa o login, e o tempo dele não conta quem tem aparelho ligado."""

    def tell(user_id: uuid.UUID) -> None:
        if not master_key_ready(settings.hash_key):
            return
        override = request.app.dependency_overrides.get(get_push_sender)
        sender = override() if override else push_sender(settings.hash_key)
        now = local_now(settings)
        notice = cases.login_notice(describe(request.headers.get("user-agent")), now)
        background.add_task(cases.tell, factory, sender, user_id, notice, now)

    return tell


LoginTeller = Annotated[Callable[[uuid.UUID], None], Depends(get_login_teller)]


class DeviceOut(BaseModel):
    id: uuid.UUID
    label: str | None
    prices: bool
    created_at: datetime
    # SHA-256 do endereço: a tela reconhece este aparelho sem o servidor devolver o endereço.
    fingerprint: str


class PhoneNoticesOut(BaseModel):
    public_key: str
    details: bool  # o aviso pode dizer quem deve e quanto, em todos os aparelhos
    dollar_below: str | None  # avisar quando o dólar (PTAX) chegar a este valor ou menos
    devices: list[DeviceOut]


class DetailsIn(BaseModel):
    details: bool


class DollarIn(BaseModel):
    dollar_below: Decimal | None = Field(gt=0, le=1000, decimal_places=4)


class DeviceIn(BaseModel):
    endpoint: str = Field(max_length=web_push.MAX_ENDPOINT)
    prices: bool = False


class SavedOut(BaseModel):
    delivered: bool


class NoticeOut(BaseModel):
    title: str
    url: str


def _dollar(db: Session, user_id: uuid.UUID) -> str | None:
    user = UserRepository(db).get(user_id)
    if user is None or user.dollar_below is None:
        return None
    return f"{user.dollar_below:.4f}"


def _wants_details(db: Session, user_id: uuid.UUID) -> bool:
    user = UserRepository(db).get(user_id)
    return user is not None and user.notice_details


@router.get("")
def phone_notices(user_id: CurrentUserId, db: DbSession, hash_key: HashKey) -> PhoneNoticesOut:
    return PhoneNoticesOut(
        public_key=web_push.public_key(hash_key),
        details=_wants_details(db, user_id),
        dollar_below=_dollar(db, user_id),
        devices=[
            DeviceOut(
                id=row.id,
                label=row.label,
                prices=row.prices,
                created_at=row.created_at,
                fingerprint=hashlib.sha256(row.endpoint.encode()).hexdigest(),
            )
            for row in PhoneRepository(db).list_for(user_id)
        ],
    )


@router.put("/device")
def save_device(
    body: DeviceIn,
    user_id: CurrentUserId,
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    sender: Annotated[cases.Sender, Depends(get_push_sender)],
    user_agent: Annotated[str | None, Header()] = None,
) -> SavedOut:
    if not web_push.valid_endpoint(body.endpoint):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Este navegador usa um serviço de avisos que a Carteira não conhece.",
        )
    # Transação própria, fechada antes do aviso: a rede não segura uma conexão do banco.
    with transaction(factory) as db:
        phones = PhoneRepository(db)
        known = {row.endpoint for row in phones.list_for(user_id)}
        if body.endpoint not in known:
            if len(known) >= cases.MAX_DEVICES:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"Já são {cases.MAX_DEVICES} aparelhos. Desligue um que não usa mais.",
                )
            AuditRepository(db).record(user_id, "phone.added", "Avisos ligados num aparelho")
        phones.save(user_id, body.endpoint, label=describe(user_agent), prices=body.prices)
    test = cases.Notice(cases.TEST_KEY, "Avisos ligados neste aparelho", "/conta")
    received = cases.deliver(
        factory, sender, user_id, [test], datetime.now(UTC), only=body.endpoint
    )
    return SavedOut(delivered=received > 0)


@router.delete("/device/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_device(device_id: uuid.UUID, user_id: CurrentUserId, db: DbSession) -> Response:
    if not PhoneRepository(db).remove(user_id, device_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aparelho não encontrado.")
    AuditRepository(db).record(user_id, "phone.removed", "Avisos desligados num aparelho")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/details", status_code=status.HTTP_204_NO_CONTENT)
def set_details(body: DetailsIn, user_id: CurrentUserId, db: DbSession) -> Response:
    user = UserRepository(db).get(user_id)
    if user is None:  # pragma: no cover - a sessão é de alguém
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conta não encontrada.")
    user.notice_details = body.details
    if not body.details:
        PhoneRepository(db).forget_details(user_id)
    AuditRepository(db).record(user_id, "phone.details", "ligado" if body.details else "desligado")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/dollar", status_code=status.HTTP_204_NO_CONTENT)
def set_dollar(body: DollarIn, user_id: CurrentUserId, db: DbSession) -> Response:
    user = UserRepository(db).get(user_id)
    if user is None:  # pragma: no cover - a sessão é de alguém
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conta não encontrada.")
    user.dollar_below = body.dollar_below
    AuditRepository(db).record(
        user_id, "phone.dollar", "desligado" if body.dollar_below is None else "ligado"
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/latest")
def latest(user_id: CurrentUserId, db: DbSession, fin: Fin) -> list[NoticeOut]:
    since = datetime.now(UTC) - cases.RECENT
    details = _wants_details(db, user_id)

    def text(row: PhoneNoticeRow) -> str:
        if not details or row.detail is None:
            return row.title
        try:
            return fin.open(cases.DETAIL, row.detail)
        except DecryptionError:
            return row.title

    return [
        NoticeOut(title=text(row), url=row.url)
        for row in PhoneRepository(db).latest(user_id, since)
    ]
