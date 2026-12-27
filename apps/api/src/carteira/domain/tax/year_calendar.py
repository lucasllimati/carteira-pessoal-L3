"""Datas do ano para o imposto de renda da pessoa física (caso datas-001).

- Informe de rendimentos: até o último dia útil de fevereiro do ano seguinte (Perguntas e
  Respostas IRPF 2026, pergunta 055).
- Declaração: a Receita publica o período a cada ano. Só entra aqui o que ela já divulgou
  (pergunta 021 para 2026); para um ano sem período, o app diz que falta, nunca repete o
  anterior como se valesse.
- PGBL: conta o aporte pago no ano, então o último dia é o último dia útil de dezembro. O
  banco pode fechar antes.
"""

from dataclasses import dataclass
from datetime import date

from carteira.domain.calendar import YearMonth
from carteira.domain.tax.business_days import last_business_day
from carteira.domain.tax.rules import LegalSource

PERGUNTAO_2026 = (
    "https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/"
    "perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf"
)
SOURCES = (LegalSource("Perguntas e Respostas IRPF 2026, perguntas 021 e 055", PERGUNTAO_2026),)
_FEBRUARY = 2
_DECEMBER = 12


@dataclass(frozen=True, slots=True)
class ReturnWindow:
    """Período de entrega da declaração de um exercício."""

    year: int
    start: date
    end: date


# Acrescente uma linha quando a Receita publicar o período do ano (em geral, em março).
RETURN_WINDOWS: tuple[ReturnWindow, ...] = (
    ReturnWindow(2026, date(2026, 3, 23), date(2026, 5, 29)),
)


@dataclass(frozen=True, slots=True)
class YearDates:
    statements_due: date
    return_year: int
    window: ReturnWindow | None  # None = a Receita ainda não divulgou
    previous: ReturnWindow | None
    pension_last_day: date


def statements_due(year: int) -> date:
    return last_business_day(YearMonth(year, _FEBRUARY))


def pension_last_day(year: int) -> date:
    return last_business_day(YearMonth(year, _DECEMBER))


def year_dates(today: date) -> YearDates:
    """As próximas datas a partir de `today` (a do dia de hoje ainda conta)."""
    due = statements_due(today.year)
    if due < today:
        due = statements_due(today.year + 1)
    windows = {window.year: window for window in RETURN_WINDOWS}
    # Passado o período do ano (ou, sem período conhecido, junho), interessa o seguinte.
    current = windows.get(today.year)
    closes = current.end if current else date(today.year, 5, 31)
    return_year = today.year if today <= closes else today.year + 1
    last_day = pension_last_day(today.year)
    if last_day < today:
        last_day = pension_last_day(today.year + 1)
    return YearDates(
        statements_due=due,
        return_year=return_year,
        window=windows.get(return_year),
        previous=windows.get(return_year - 1),
        pension_last_day=last_day,
    )
