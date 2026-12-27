"""Backup do dia feito pela API: quando roda e quando não."""

from datetime import UTC, datetime, timedelta

import pytest

from carteira.api.maintenance import back_up_today
from carteira.application.daily_backup import RUNNING, run_if_due
from carteira.core.config import Settings

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)


def test_once_a_day_by_the_newest_file() -> None:
    made: list[int] = []
    assert run_if_due(None, NOW, lambda: made.append(1))
    assert not run_if_due(NOW - timedelta(hours=19), NOW, lambda: made.append(1))
    assert run_if_due(NOW - timedelta(hours=20), NOW, lambda: made.append(1))
    assert len(made) == 2


def test_never_two_at_once_and_a_failure_frees_the_next() -> None:
    with RUNNING:
        assert not run_if_due(None, NOW, lambda: None)

    def broken() -> None:
        raise OSError

    with pytest.raises(OSError):  # noqa: PT011 - só importa que o erro suba
        run_if_due(None, NOW, broken)
    assert run_if_due(None, NOW, lambda: None)


def test_without_folder_and_key_nothing_runs() -> None:
    settings = Settings(app_env="test", backup_dir="", backup_age_recipient="")
    assert back_up_today(None, settings) is False  # type: ignore[arg-type]
