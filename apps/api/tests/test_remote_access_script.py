"""`scripts/remote_access.py`: o que precisa estar certo antes de abrir o app para o celular."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import SecretStr

from carteira.core.config import Settings

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "remote_access.py"
HOST = "casa.rede.ts.net"
BASE = f"https://{HOST}"
SAFE = dict.fromkeys(
    ("content-security-policy", "strict-transport-security", "x-frame-options"), "x"
)


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("remote_access_script", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def ready(**changes: object) -> Settings:
    base = Settings(
        trust_tailscale_ip=True,
        trust_cloudflare_ip=False,
        allow_registration=False,
        webauthn_rp_id=HOST,
        webauthn_origins=BASE,
        postgres_app_user="carteira_app",
        postgres_app_password=SecretStr("segredo-de-teste"),
    )
    return base.model_copy(update=changes)


@pytest.mark.parametrize(
    ("status", "host"),
    [
        ({"BackendState": "Running", "Self": {"DNSName": "Casa.rede.ts.net."}}, HOST),
        ({"BackendState": "NeedsLogin", "Self": {"DNSName": "casa.rede.ts.net."}}, None),
        ({"BackendState": "Running", "Self": {"DNSName": ""}}, None),
        ({"BackendState": "Running", "Self": None}, None),
    ],
)
def test_the_address_comes_only_from_a_connected_tailscale(
    script: ModuleType, status: dict[str, object], host: str | None
) -> None:
    assert script.address_of(json.dumps(status)) == host
    assert script.address_of("isto não é json") is None


def test_ready_settings_pass_and_each_gap_is_caught(script: ModuleType) -> None:
    def failing(settings: Settings) -> list[str]:
        return [c.text for c in script.settings_checks(settings, HOST) if not c.ok]

    assert failing(ready()) == []
    assert len(failing(ready(trust_tailscale_ip=False))) == 1
    assert len(failing(ready(webauthn_rp_id="localhost"))) == 1
    assert len(failing(ready(allow_registration=True))) == 1
    assert len(failing(ready(postgres_app_user=""))) == 1


def test_no_check_shows_a_secret(script: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    script.show(script.settings_checks(ready(webauthn_rp_id="x"), HOST))
    assert "segredo-de-teste" not in capsys.readouterr().out


def test_only_the_public_address_demands_the_backup(script: ModuleType) -> None:
    good, backup = script.Check(ok=True, text="a"), script.Check(False, "b", "c", public_only=True)
    assert script.allowed([good, backup], public=False)
    assert not script.allowed([good, backup], public=True)
    assert not script.allowed([script.Check(ok=False, text="a")], public=False)


def test_the_backup_must_be_recent(script: ModuleType, tmp_path: Path) -> None:
    now = 1_000_000_000.0
    settings = ready(backup_copy_dir=str(tmp_path))
    assert not script.backup_check(settings, now).ok  # pasta vazia
    copy = tmp_path / "carteira.age"
    copy.write_bytes(b"x")
    os.utime(copy, (now, now))
    assert script.backup_check(settings, now + 6 * script.DAY).ok
    assert not script.backup_check(settings, now + 8 * script.DAY).ok
    assert not script.backup_check(ready(backup_copy_dir=""), now).ok


def test_development_mode_is_noticed_by_the_open_docs(script: ModuleType) -> None:
    def oks(docs: int, health: int) -> list[bool]:
        answers = {"/docs": docs, "/api/health": health}
        checks = script.running_checks(
            lambda url: (next(c for end, c in answers.items() if url.endswith(end)), {})
        )
        return [c.ok for c in checks]

    assert oks(404, 200) == [True, True]
    assert oks(200, 200) == [True, False]
    assert oks(0, 0) == [False, False]


def test_a_port_open_on_the_home_network_is_named(script: ModuleType) -> None:
    assert script.port_check(["192.168.0.5"], lambda _a, _p: False).ok
    check = script.port_check(["192.168.0.5"], lambda _a, port: port == 5432)
    assert not check.ok
    assert "o banco" in check.fix


def test_what_the_open_address_must_not_show(script: ModuleType) -> None:
    def problems(answers: dict[str, tuple[int, dict[str, str]]]) -> list[str]:
        return script.exposed_problems(  # type: ignore[no-any-return]
            lambda url: answers.get(url.removeprefix(BASE), (404, {})), BASE
        )

    assert problems({"": (200, SAFE)}) == []
    assert problems({"": (200, SAFE), "/api/docs": (200, {})}) == ["/api/docs está visível"]
    assert len(problems({"": (200, {})})) == 3
    assert problems({}) == ["a página não abriu (resposta 404)"]


@pytest.mark.parametrize(("public", "kind"), [(True, "funnel"), (False, "serve")])
def test_an_unsafe_address_is_closed_right_away(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch, *, public: bool, kind: str
) -> None:
    calls: list[tuple[str, ...]] = []

    def fake(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(tuple(args[1:]))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(script.subprocess, "run", fake)
    monkeypatch.setattr(script, "fetch", lambda _url: (200, {}))

    assert script.open_address("tailscale", HOST, public=public) == 1
    reset = [("funnel", "reset"), ("serve", "reset")]
    assert calls == [*reset, (kind, "--bg", "3000"), *reset]


def test_a_safe_address_stays_open(script: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, ...]] = []

    def fake(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(tuple(args[1:]))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(script.subprocess, "run", fake)
    monkeypatch.setattr(script, "fetch", lambda url: (200, SAFE) if url == BASE else (404, {}))

    assert script.open_address("tailscale", HOST, public=False) == 0
    assert calls[-1] == ("serve", "--bg", "3000")
