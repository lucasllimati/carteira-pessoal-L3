"""Índice de um dia da CVM com dois pedidos ao mesmo tempo."""

import threading
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor

from carteira.adapters.market_data.cvm_files import INDEX_SECONDS, DailyIndex


def test_without_any_index_the_second_request_waits_for_the_first() -> None:
    started, release = threading.Event(), threading.Event()
    builds: list[int] = []

    def build() -> Mapping[str, int]:
        builds.append(1)
        started.set()
        release.wait(5)
        return {"ABCD": 1}

    index = DailyIndex("teste", build, lambda: 1.0)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(index.current)
        assert started.wait(5)
        second = pool.submit(index.current)
        release.set()

        assert first.result(5) == second.result(5) == {"ABCD": 1}
    assert len(builds) == 1


def test_with_yesterdays_index_nobody_waits() -> None:
    now = [1.0]
    started, release = threading.Event(), threading.Event()
    builds: list[int] = []

    def build() -> Mapping[str, int]:
        builds.append(1)
        if len(builds) == 1:
            return {"ABCD": 1}
        started.set()
        release.wait(5)
        return {"ABCD": 2}

    index = DailyIndex("teste", build, lambda: now[0])
    index.current()
    now[0] += INDEX_SECONDS + 1
    with ThreadPoolExecutor(max_workers=1) as pool:
        renewing = pool.submit(index.current)
        assert started.wait(5)

        assert index.current() == {"ABCD": 1}  # a tela segue com o de ontem
        release.set()
        assert renewing.result(5) == {"ABCD": 2}
