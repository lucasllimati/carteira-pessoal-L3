"""Limite de relatórios pesados em paralelo (IR mensal e IRPF), em memória, um processo.

Cada relatório reproduz o ledger inteiro (até 50 mil lançamentos) e segura uma conexão
do banco. Sem limite, uma pessoa com a conta cheia (ou uma sessão roubada) esgotaria o
pool com pedidos em paralelo e travaria o app da família. Então:

- no máximo **um** relatório por pessoa de cada vez (o segundo recebe 429 na hora);
- no máximo `MAX_CONCURRENT_REPORTS` no processo; quem passar espera até
  `REPORT_WAIT_SECONDS` e depois recebe 503.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore, Lock

MAX_CONCURRENT_REPORTS = 2
REPORT_WAIT_SECONDS = 2.0


class ReportBusyError(Exception):
    """Relatório recusado por excesso de pedidos (`per_user`: já há um desta pessoa)."""

    def __init__(self, *, per_user: bool) -> None:
        super().__init__("per_user" if per_user else "global")
        self.per_user = per_user


class ReportGate:
    def __init__(
        self, total: int = MAX_CONCURRENT_REPORTS, wait_seconds: float = REPORT_WAIT_SECONDS
    ) -> None:
        self.total = total  # vagas no processo (o pool do banco precisa caber todas)
        self._slots = BoundedSemaphore(total)
        self._wait = wait_seconds
        self._running: set[uuid.UUID] = set()
        self._lock = Lock()

    @contextmanager
    def slot(self, user_id: uuid.UUID) -> Iterator[None]:
        with self._lock:
            if user_id in self._running:
                raise ReportBusyError(per_user=True)
            self._running.add(user_id)
        try:
            if not self._slots.acquire(timeout=self._wait):
                raise ReportBusyError(per_user=False)
            try:
                yield
            finally:
                self._slots.release()
        finally:
            with self._lock:
                self._running.discard(user_id)


_GATE = ReportGate()


def get_report_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _GATE


# A série de valor (`GET /portfolio/value-history`) também reproduz o ledger e lê muitos
# preços: a mesma regra, numa trava própria (não disputa vaga com os relatórios fiscais).
_SERIES_GATE = ReportGate()


def get_series_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _SERIES_GATE


# Faixa de preço e gráficos pequenos de Posições (`GET /portfolio/price-ranges` e
# `GET /portfolio/price-trends`): reproduz o ledger e lê os fechamentos como a
# evolução. Trava própria: numa busca de cache frio a vaga fica presa na ida ao provedor, e
# duas pessoas abrindo Oportunidades não podem travar a evolução da família com 503.
_RANGES_GATE = ReportGate()


def get_price_ranges_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _RANGES_GATE


# Central de inconsistências: reproduz o ledger e, com cotações, lê os fechamentos de
# cada negociação. Trava própria, para não tirar a vaga da evolução na mesma tela.
_ISSUES_GATE = ReportGate()


def get_issues_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _ISSUES_GATE


# Rentabilidade (ADR 0015): monta a série de valor e busca os índices. Trava própria: a
# Análise pede a evolução e a rentabilidade ao mesmo tempo, e uma não pode tirar a vaga
# da outra (daria 429 na tela).
_RETURNS_GATE = ReportGate()


def get_returns_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _RETURNS_GATE


# De onde veio o resultado (`GET /portfolio/contributions`): reproduz o ledger e lê os
# fechamentos como a evolução, que abre na mesma tela. Trava própria pelo mesmo motivo.
_CONTRIBUTIONS_GATE = ReportGate()


def get_contributions_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _CONTRIBUTIONS_GATE


# O ganho mês a mês (`GET /portfolio/monthly-gains`): abre na mesma tela do resultado por
# ativo e lê os mesmos dados; trava própria pelo mesmo motivo.
_MONTHLY_GAINS_GATE = ReportGate()


def get_monthly_gains_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _MONTHLY_GAINS_GATE


# Ativos lado a lado (`GET /market/side-by-side`): lê anos de fechamentos e pergunta ao Yahoo.
_SIDE_BY_SIDE_GATE = ReportGate()


def get_side_by_side_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _SIDE_BY_SIDE_GATE


# Como a carteira mudou (`GET /portfolio/snapshot`): reproduz o ledger e lê os fechamentos
# de duas datas; abre na mesma tela da evolução e do resultado, então tem trava própria.
_SNAPSHOT_GATE = ReportGate()


def get_snapshot_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _SNAPSHOT_GATE


# Busca de proventos na B3: chama um terceiro e segura uma conexão; uma por pessoa.
_INCOME_SYNC_GATE = ReportGate()


def get_income_sync_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _INCOME_SYNC_GATE


# Conferência dos proventos com o Yahoo: até 100 pedidos ao terceiro; uma por pessoa.
_INCOME_CHECK_GATE = ReportGate()


def get_income_check_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _INCOME_CHECK_GATE


# Finanças (ADR 0014): fatura do cartão e prévia de planilha decifram e leem muito; uma
# por pessoa de cada vez e no máximo duas no processo.
_FINANCE_GATE = ReportGate()


def get_finance_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _FINANCE_GATE


# Sugestões pelo histórico de Finanças: decifram até 25 meses. Trava própria para abrir
# junto com a projeção ou a fatura (que usam a de Finanças) sem 429 entre elas.
_FINANCE_SUGGESTIONS_GATE = ReportGate()


def get_finance_suggestions_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _FINANCE_SUGGESTIONS_GATE


# Procurar movimentos de caixinha decifra o histórico; trava própria, pelo mesmo motivo.
_FINANCE_SAVINGS_GATE = ReportGate()


def get_finance_savings_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _FINANCE_SAVINGS_GATE


# Open Finance: espera a Pluggy por até 45 s. Trava própria: as telas de Finanças abrem enquanto
# ele traz os lançamentos.
_FINANCE_BANK_GATE = ReportGate()


def get_finance_bank_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _FINANCE_BANK_GATE


# Notas de corretagem: abrir um PDF sobe um processo; uma por pessoa e duas no app.
_NOTES_GATE = ReportGate()


def get_notes_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _NOTES_GATE


def get_profile_suggest_gate() -> ReportGate:
    """A mesma trava da busca de proventos (ADR 0012): uma busca na B3 por pessoa de cada
    vez e no máximo duas no processo, qualquer que seja a rota (substituível nos testes)."""
    return _INCOME_SYNC_GATE


# Carteira compartilhada: reproduz o ledger de outra pessoa; trava própria.
_SHARED_GATE = ReportGate()


def get_shared_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _SHARED_GATE


# Número mágico: reproduz o ledger e lê todos os proventos; trava própria.
_MAGIC_GATE = ReportGate()


def get_magic_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _MAGIC_GATE


# Aporte planejado e feito: reproduz o ledger e lê os movimentos dos investimentos; trava
# própria porque abre na mesma tela do número mágico.
_CONTRIBUTION_PLAN_GATE = ReportGate()
_DOLLAR_ACCOUNT_GATE = ReportGate()


def get_contribution_plan_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _CONTRIBUTION_PLAN_GATE


# Patrimônio mês a mês: reproduz o ledger e lê os investimentos; trava própria (a Visão
# geral pede junto com a evolução).
_NET_WORTH_GATE = ReportGate()


def get_net_worth_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _NET_WORTH_GATE


# Planilha da carteira (ADR 0024): gerar e comparar leem todos os lançamentos.
_SHEET_GATE = ReportGate()


def get_sheet_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _SHEET_GATE


# A conta em dólar reproduz o ledger, monta a série de valor e apura o imposto do exterior.
def get_dollar_account_gate() -> ReportGate:
    """Um por processo (substituível nos testes)."""
    return _DOLLAR_ACCOUNT_GATE
