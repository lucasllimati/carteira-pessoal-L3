"""Rótulo do aparelho a partir do User-Agent: só palavras de uma lista fixa."""

import pytest

from carteira.core.devices import _BROWSERS, _SYSTEMS, describe

WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "


@pytest.mark.parametrize(
    ("user_agent", "label"),
    [
        (WINDOWS + "Chrome/140.0.0.0 Safari/537.36", "Chrome no Windows"),
        (WINDOWS + "Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0", "Edge no Windows"),
        (WINDOWS + "Chrome/140.0.0.0 Safari/537.36 OPR/120.0.0.0", "Opera no Windows"),
        (
            "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0",
            "Firefox no Linux",
        ),
        (
            IPHONE + "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
            "Safari no iPhone",
        ),
        (IPHONE + "(KHTML, like Gecko) CriOS/140.0 Mobile/15E148 Safari/604.1", "Chrome no iPhone"),
        (
            "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/140.0.0.0 Mobile Safari/537.36",
            "Chrome no Android",
        ),
        (MAC + "Version/18.0 Safari/605.1.15", "Safari no Mac"),
        ("curl/8.5.0", None),
        ("", None),
        (None, None),
    ],
)
def test_describes_browser_and_system(user_agent: str | None, label: str | None) -> None:
    assert describe(user_agent) == label


def test_never_repeats_what_the_caller_wrote() -> None:
    hostile = "<script>alert(1)</script> Chrome/1 Windows ana@example.com 10.0.0.7"

    assert describe(hostile) == "Chrome no Windows"


def test_every_label_fits_the_column() -> None:
    longest = max(len(f"{b} no {s}") for _, b in _BROWSERS for _, s in _SYSTEMS)

    assert longest <= 40
