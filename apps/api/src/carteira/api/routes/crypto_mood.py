"""Medo e ganância em cripto (ADR 0064): `GET /market/crypto-mood?quotes=true`.

Só com o opt-in de cotações; o pedido à fonte é fixo e nada da pessoa sai. Sem ele, ou sem
resposta, a lista vem vazia.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from carteira.api.deps import get_crypto_mood_provider, logged_in_user_id, require_web_client
from carteira.domain.market_mood import CryptoMoodProvider, Mood, mood_of

router = APIRouter(
    prefix="/market",
    tags=["mercado"],
    dependencies=[Depends(require_web_client), Depends(logged_in_user_id)],
)


class MoodDayOut(BaseModel):
    date: date
    value: int  # de 0 (medo extremo) a 100 (ganância extrema)
    mood: Mood


@router.get("/crypto-mood")
def crypto_mood(
    *,
    provider: Annotated[CryptoMoodProvider | None, Depends(get_crypto_mood_provider)],
    quotes: Annotated[bool, Query(description="Busca o índice público")] = False,
) -> list[MoodDayOut]:
    days = provider.days() if quotes and provider else ()
    return [MoodDayOut(date=d.day, value=d.value, mood=mood_of(d.value)) for d in days]
