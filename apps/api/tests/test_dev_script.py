"""`scripts/dev.py`: backup antes de migrar o banco de uso e o modo de produção."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "dev.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("dev_script", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("current", "pending"),
    [
        ("", False),  # banco novo: não há o que perder
        ("0037 (head)\n", False),
        ("0036\n", True),
        ("a1b2c3d4e5f6\n", True),  # id sem número também conta
        ("INFO  [alembic] Context impl PostgresqlImpl.\n0036\n", True),
    ],
)
def test_backup_is_needed_only_with_data_and_a_pending_migration(
    current: str, pending: bool
) -> None:
    assert load().needs_backup(current) is pending


@pytest.mark.parametrize(
    ("backed_up", "answer", "goes"),
    [(True, "", True), (False, "sim", True), (False, "", False), (False, "s", False)],
)
def test_without_a_backup_only_an_explicit_yes_migrates(
    backed_up: bool, answer: str, goes: bool
) -> None:
    assert load().may_migrate(backed_up=backed_up, ask=lambda _: answer) is goes


def test_no_terminal_to_ask_means_no() -> None:
    def closed(_: str) -> str:
        raise EOFError

    assert load().may_migrate(backed_up=False, ask=closed) is False


def test_production_never_reloads_and_both_modes_listen_only_here() -> None:
    dev = load()
    prod = dev.commands("uv", "pnpm", prod=True)
    local = dev.commands("uv", "pnpm", prod=False)

    assert "--reload" in local["api"]
    assert "--reload" not in prod["api"]
    assert "--no-proxy-headers" in prod["api"]
    assert prod["web"][-1] == "start"
    for api in (prod["api"], local["api"]):
        assert api[api.index("--host") + 1] == "127.0.0.1"


def test_production_overrides_the_environment_only_when_asked() -> None:
    dev = load()

    assert dev.environment({"APP_ENV": "local", "A": "1"}, prod=True) == {
        "APP_ENV": "prod",
        "A": "1",
        "APP_LOG_FILE": str(dev.ROOT / "logs" / "api.log"),
    }
    assert dev.environment({"APP_LOG_FILE": "x"}, prod=True)["APP_LOG_FILE"] == "x"
    assert dev.environment({"A": "1"}, prod=False) == {"A": "1"}


class FakeProcess:
    """Vivo por algumas consultas e depois encerrado."""

    def __init__(self, polls: int) -> None:
        self.polls = polls

    def poll(self) -> int | None:
        self.polls -= 1
        return None if self.polls >= 0 else 1


@pytest.mark.parametrize(("restarts", "started"), [(0, []), (2, ["web", "web"])])
def test_a_fallen_service_is_restarted_up_to_the_limit(restarts: int, started: list[str]) -> None:
    names: list[str] = []

    def restart(name: str) -> FakeProcess:
        names.append(name)
        return FakeProcess(1)

    load().supervise(
        {"api": FakeProcess(1000), "web": FakeProcess(1)},
        restart,
        restarts=restarts,
        pause=lambda _: None,
    )

    assert names == started


@pytest.mark.parametrize(
    ("query", "runs"),
    [
        ("        STATE              : 4  RUNNING \n", True),
        ("        ESTADO             : 1  STOPPED \n", False),
        ("        TYPE               : 10  WIN32_OWN_PROCESS \n        STATE : 1 STOPPED\n", False),
        ("", False),
    ],
)
def test_the_tunnel_service_state_is_read_in_any_language(query: str, runs: bool) -> None:
    assert load().service_runs(query) is runs


@pytest.mark.parametrize(
    ("status", "shares"),
    [
        ('{"AllowFunnel": {"pc.rede.ts.net:443": true}}', True),
        ('{"AllowFunnel": {"pc.rede.ts.net:443": false}}', False),
        ('{"Web": {"pc.rede.ts.net:443": {}}}', False),  # só dentro da rede (serve)
        ("{}", False),
        ("null", False),
        ("", False),
        ("No serve config", False),
    ],
)
def test_the_funnel_is_only_open_when_tailscale_says_so(status: str, shares: bool) -> None:
    assert load().funnel_shares(status) is shares
