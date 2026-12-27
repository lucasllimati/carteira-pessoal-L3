"""`pnpm backup:setup`: o que muda no `.env` e o que nunca muda."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "backup_setup.py"
_spec = importlib.util.spec_from_file_location("backup_setup", SCRIPT)
assert _spec is not None
assert _spec.loader is not None
setup = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(setup)


def test_only_the_backup_lines_change() -> None:
    text = "APP_ENV=local\nBACKUP_DIR=\n# BACKUP_DIR=exemplo\nOUTRA=a=b"
    done = setup.with_backup(text, Path("D:/Backups"), "age1abc")
    assert done == (
        "APP_ENV=local\n# BACKUP_DIR=exemplo\nOUTRA=a=b\n"
        "BACKUP_DIR=D:/Backups\nBACKUP_AGE_RECIPIENT=age1abc\n"
    )


@pytest.mark.parametrize("line", ["BACKUP_DIR=D:/x", "BACKUP_AGE_RECIPIENT = age1abc"])
def test_a_configured_backup_is_never_replaced(line: str) -> None:
    assert setup.already_set(f"A=1\n{line}\n")


def test_empty_or_commented_lines_are_not_a_configuration() -> None:
    assert not setup.already_set("BACKUP_DIR=\n# BACKUP_DIR=D:/x\nBACKUP_AGE_RECIPIENT=  # nada\n")


def test_the_env_file_is_untouched_when_already_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text("BACKUP_DIR=D:/x\n", encoding="utf-8")
    monkeypatch.setattr(setup, "ENV", env)
    with pytest.raises(SystemExit, match="já está configurado"):
        setup.main()
    assert env.read_text(encoding="utf-8") == "BACKUP_DIR=D:/x\n"


def test_the_key_command_answers_what_the_script_reads(tmp_path: Path) -> None:
    key = tmp_path / "chave.agekey"
    found = setup._PUBLIC.search(setup.admin("backup-keygen", "--out", str(key)))
    assert found is not None
    assert "AGE-SECRET-KEY-" in key.read_text(encoding="utf-8")


def test_the_whole_path_writes_the_env_and_checks_the_first_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env, folder, key = tmp_path / ".env", tmp_path / "backups", tmp_path / "chave.agekey"
    env.write_text("APP_ENV=local\n", encoding="utf-8")
    steps: list[str] = []

    def admin(*args: str) -> str:
        steps.append(args[0])
        if args[0] == "backup":
            assert "BACKUP_AGE_RECIPIENT=age1abc" in env.read_text(encoding="utf-8")
            (folder / "carteira-20261228T120000Z.dump.age").write_bytes(b"x")
        return "BACKUP_AGE_RECIPIENT=age1abc\n"

    answers = iter([str(folder), str(key)])
    monkeypatch.setattr(setup, "ENV", env)
    monkeypatch.setattr(setup, "admin", admin)
    monkeypatch.setattr("builtins.input", lambda _question: next(answers))
    setup.main()
    assert steps == ["backup-keygen", "backup", "backup-check"]
