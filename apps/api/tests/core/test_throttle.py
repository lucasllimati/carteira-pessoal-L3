from carteira.api import throttle as module
from carteira.api.throttle import LoginThrottle


def test_attempt_is_counted_before_verification_and_reset_on_success() -> None:
    limiter = LoginThrottle()

    for _ in range(module.MAX_FAILURES):
        assert limiter.attempt({"k": module.MAX_FAILURES})
    assert not limiter.attempt({"k": module.MAX_FAILURES})

    limiter.reset("k")
    assert limiter.attempt({"k": module.MAX_FAILURES})


def test_number_of_tracked_keys_is_bounded(monkeypatch: object) -> None:
    import pytest  # noqa: PLC0415

    mp = pytest.MonkeyPatch()
    mp.setattr(module, "MAX_TRACKED_KEYS", 3)
    try:
        limiter = LoginThrottle()
        for i in range(10):
            limiter.attempt({f"k{i}": 5})
        assert limiter.tracked_keys() <= 3
    finally:
        mp.undo()


def test_attempt_records_nothing_when_any_key_is_over_its_limit() -> None:
    limiter = LoginThrottle()
    assert limiter.attempt({"ip": 1})

    assert not limiter.attempt({"pair-new": 5, "ip": 1})

    # a chave nova não foi criada: um IP bloqueado não infla o limitador
    assert limiter.tracked_keys() == 1


def test_each_key_has_its_own_limit() -> None:
    limiter = LoginThrottle()
    for _ in range(2):
        assert limiter.attempt({"pair": 2, "ip": 3})

    assert not limiter.attempt({"pair": 2, "ip": 3})
    assert limiter.attempt({"other-pair": 2, "ip": 3})
