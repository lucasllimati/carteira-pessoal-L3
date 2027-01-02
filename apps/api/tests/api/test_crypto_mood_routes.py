"""Medo e ganância em cripto (banco real, fonte falsa)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from test_price_ranges_routes import login_with_portfolio

from carteira.api.deps import get_crypto_mood_provider
from carteira.domain.market_mood import MoodDay

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
URL = "/market/crypto-mood"


class FakeMood:
    def days(self) -> tuple[MoodDay, ...]:
        return (MoodDay(date(2026, 12, 31), 19), MoodDay(date(2027, 1, 1), 60))


def test_only_with_quotes_and_signed_in(api: TestClient) -> None:
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_crypto_mood_provider] = FakeMood
    try:
        assert api.get(f"{URL}?quotes=true", headers=WEB).status_code == 401
        login_with_portfolio(api)
        assert api.get(f"{URL}?quotes=true").status_code == 403
        assert api.get(URL, headers=WEB).json() == []
        assert api.get(f"{URL}?quotes=true", headers=WEB).json() == [
            {"date": "2026-12-31", "value": 19, "mood": "extreme_fear"},
            {"date": "2027-01-01", "value": 60, "mood": "greed"},
        ]
        overrides[get_crypto_mood_provider] = lambda: None
        assert api.get(f"{URL}?quotes=true", headers=WEB).json() == []
    finally:
        overrides.pop(get_crypto_mood_provider, None)
