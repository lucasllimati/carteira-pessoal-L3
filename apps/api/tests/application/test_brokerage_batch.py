"""Leitura de vários PDFs de uma vez: um prazo para o envio inteiro."""

from collections.abc import Iterator

from carteira.adapters.connectors.sinacor.pdf import NotAPdfError
from carteira.application import brokerage_notes as cases


def clock(*times: float) -> Iterator[float]:
    return iter(times)


def test_files_past_the_time_budget_are_not_opened() -> None:
    ticks = clock(0, 0, cases.BATCH_SECONDS + 1)

    found = cases.read_files([b"a", b"b"], "", clock=ticks.__next__)

    first, second = (item.problem for item in found)
    assert isinstance(first, NotAPdfError)
    assert isinstance(second, cases.BatchTimeError)
