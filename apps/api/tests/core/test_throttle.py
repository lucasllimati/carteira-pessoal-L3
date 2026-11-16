from carteira.api import throttle as module
from carteira.api.throttle import LoginThrottle


def test_attempt_is_counted_before_verification_and_reset_on_success() -> None:
    limiter = LoginThrottle()

    for _ in range(module.MAX_FAILURES):
        assert limiter.attempt(["k"], limit=module.MAX_FAILURES)
    assert not limiter.attempt(["k"], limit=module.MAX_FAILURES)

    limiter.reset("k")
    assert limiter.attempt(["k"], limit=module.MAX_FAILURES)


def test_number_of_tracked_keys_is_bounded(monkeypatch: object) -> None:
    import pytest  # noqa: PLC0415

    mp = pytest.MonkeyPatch()
    mp.setattr(module, "MAX_TRACKED_KEYS", 3)
    try:
        limiter = LoginThrottle()
        for i in range(10):
            limiter.attempt([f"k{i}"], limit=5)
        assert limiter.tracked_keys() <= 3
    finally:
        mp.undo()
