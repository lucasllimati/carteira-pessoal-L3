"""Leitura de vários PDFs de uma vez: um prazo para o envio inteiro."""

import uuid
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import cast

import pytest

from carteira.adapters.connectors.sinacor.parser import NotesResult
from carteira.adapters.connectors.sinacor.pdf import NotAPdfError
from carteira.adapters.persistence.repositories import BrokerageNoteRepository
from carteira.application import brokerage_notes as cases
from carteira.application.imports import Repositories
from carteira.domain.brokerage import BrokerageNote


def clock(*times: float) -> Iterator[float]:
    return iter(times)


def test_files_past_the_time_budget_are_not_opened() -> None:
    ticks = clock(0, 0, cases.BATCH_SECONDS + 1)

    found = cases.read_files([b"a", b"b"], "", clock=ticks.__next__)

    first, second = (item.problem for item in found)
    assert isinstance(first, NotAPdfError)
    assert isinstance(second, cases.BatchTimeError)


def test_an_upload_with_too_many_notes_is_refused_before_matching() -> None:
    day = date(2026, 3, 10)
    many = tuple(
        BrokerageNote(str(number), day, day, (), Decimal(0), Decimal(0))
        for number in range(cases.MAX_NOTES_PER_UPLOAD + 1)
    )
    nothing = cast("Repositories", None)

    with pytest.raises(cases.TooManyNotesError):
        cases.preview(
            nothing,
            cast("BrokerageNoteRepository", None),
            uuid.uuid4(),
            [NotesResult(list(many), [])],
        )
