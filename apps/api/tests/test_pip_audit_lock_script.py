"""`scripts/pip_audit_lock.py`: o aviso aceito vale só até a data e nunca sem motivo."""

import importlib.util
from datetime import date
from pathlib import Path
from types import ModuleType

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "pip_audit_lock.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("pip_audit_lock_script", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_an_accepted_advisory_is_ignored_until_its_date() -> None:
    audit = load()
    (vuln, (_reason, until)) = next(iter(audit.ACCEPTED.items()))

    assert audit.active_ignores(date(2026, 12, 22)) == [vuln]
    assert audit.active_ignores(until) == [vuln]


def test_after_the_date_the_advisory_fails_again() -> None:
    audit = load()
    (_vuln, (_reason, until)) = next(iter(audit.ACCEPTED.items()))

    assert audit.active_ignores(date(until.year + 1, until.month, until.day)) == []


def test_every_accepted_advisory_has_a_reason_and_a_limited_date() -> None:
    audit = load()

    for vuln, (reason, until) in audit.ACCEPTED.items():
        assert vuln.startswith(("CVE-", "GHSA-", "PYSEC-"))
        assert len(reason) > 40
        assert isinstance(until, date)
