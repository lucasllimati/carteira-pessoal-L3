"""Aviso de backup: só a data do último, nunca o caminho."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import app_settings

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient) -> None:
    body = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


@pytest.fixture
def folder(api: TestClient, tmp_path: Path) -> Iterator[Path]:
    base = api.app.state.settings  # type: ignore[attr-defined]
    changed = base.model_copy(update={"backup_dir": str(tmp_path)})
    api.app.dependency_overrides[app_settings] = lambda: changed  # type: ignore[attr-defined]
    yield tmp_path
    api.app.dependency_overrides.pop(app_settings, None)  # type: ignore[attr-defined]


def status_of(api: TestClient) -> dict[str, object]:
    return api.get("/account/backup-status", headers=WEB).json()  # type: ignore[no-any-return]


def test_the_newest_backup_is_reported_without_its_path(api: TestClient, folder: Path) -> None:
    sign_up(api)
    for name in (
        "carteira-20260101T030000Z.dump.age",
        "carteira-20260301T030000Z.dump.age",
        "carteira-29990101T030000Z.dump.age",
        "anotacoes.txt",
    ):
        (folder / name).write_bytes(b"x")

    response = api.get("/account/backup-status", headers=WEB)

    assert response.json() == {"configured": True, "last_at": "2026-03-01T03:00:00Z"}
    assert str(folder) not in response.text


def test_empty_or_missing_folder_has_no_backup(api: TestClient, folder: Path) -> None:
    sign_up(api)

    assert status_of(api) == {"configured": True, "last_at": None}
    folder.rmdir()
    assert status_of(api) == {"configured": True, "last_at": None}


def test_without_a_folder_it_is_not_configured(api: TestClient) -> None:
    base = api.app.state.settings  # type: ignore[attr-defined]
    off = base.model_copy(update={"backup_dir": ""})
    api.app.dependency_overrides[app_settings] = lambda: off  # type: ignore[attr-defined]
    sign_up(api)

    result = status_of(api)

    api.app.dependency_overrides.pop(app_settings, None)  # type: ignore[attr-defined]
    assert result == {"configured": False, "last_at": None}


def test_backup_status_needs_a_session(api: TestClient) -> None:
    assert api.get("/account/backup-status", headers=WEB).status_code == 401
