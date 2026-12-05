"""`scripts/dev.py`: quando fazer backup antes de migrar o banco de uso."""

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
