"""Limite de relatórios fiscais em paralelo: um por pessoa e poucos no processo."""

import uuid

import pytest

from carteira.api.report_gate import ReportBusyError, ReportGate

ANA, BIA, CAIO = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def test_one_report_per_person_at_a_time() -> None:
    gate = ReportGate(total=2, wait_seconds=0)

    with gate.slot(ANA), pytest.raises(ReportBusyError) as busy, gate.slot(ANA):
        pass

    assert busy.value.per_user is True


def test_the_process_limit_refuses_the_extra_report() -> None:
    gate = ReportGate(total=2, wait_seconds=0)

    with gate.slot(ANA), gate.slot(BIA), pytest.raises(ReportBusyError) as busy, gate.slot(CAIO):
        pass

    assert busy.value.per_user is False


class _BoomError(Exception):
    pass


def test_slots_come_back_after_errors() -> None:
    gate = ReportGate(total=1, wait_seconds=0)

    with pytest.raises(_BoomError), gate.slot(ANA):
        raise _BoomError

    with gate.slot(ANA), pytest.raises(ReportBusyError), gate.slot(BIA):
        pass  # a vaga única está com ANA de novo
    with gate.slot(BIA):
        pass
