"""Dados do FII nos informes que o próprio fundo entrega à CVM: valor patrimonial da cota,
cotistas e vacância.

A vacância é a área vaga dos imóveis para renda prontos, ponderada pela área de cada um. Os
números são declarados pelo fundo e a CVM não os corrige: alguns preenchem a **ocupação** no
campo da vacância (92% num fundo de shoppings cheio). Acima de `DOUBTFUL_VACANCY` o app não
afirma nada, só avisa. O corte é nosso, não é regra da CVM.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Protocol

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

DOUBTFUL_VACANCY = Decimal(50)
_CENT = Decimal("0.01")
_THOUSANDTH = Decimal("0.001")
# Fora disso o preço e o valor patrimonial não são da mesma cota (dado errado do informe).
_PLAUSIBLE = (Decimal("0.1"), Decimal(10))
# Desdobramento: a cota muda por um número inteiro e o patrimônio do fundo quase não muda.
_MIN_SPLIT = Decimal("1.8")
_SPLIT_SLACK = Decimal("0.1")
_WORTH_SLACK = Decimal("0.2")


@dataclass(frozen=True, slots=True)
class Building:
    area: Decimal
    vacancy: Decimal | None  # fração vaga, de 0 a 1


@dataclass(frozen=True, slots=True)
class Vacancy:
    reference: date  # fim do trimestre
    percent: Decimal  # 0 a 100, 2 casas
    buildings: int

    @property
    def doubtful(self) -> bool:
        return self.percent > DOUBTFUL_VACANCY


@dataclass(frozen=True, slots=True)
class FundReport:
    reference: date  # mês do informe (dia 1º)
    book_value: Decimal  # valor patrimonial por cota, em reais
    net_worth: Decimal | None
    holders: int | None
    vacancy: Vacancy | None = None
    vacancy_before: Vacancy | None = None  # a do trimestre anterior, para ver a mudança


@dataclass(frozen=True, slots=True)
class FundPlace:
    """O lugar de um fundo entre todos os que têm o dado no mês: 1 é o maior."""

    place: int
    total: int


def fund_places(
    reports: Mapping[str, FundReport], root: str
) -> tuple[FundPlace | None, FundPlace | None]:
    """Lugar em patrimônio e em cotistas. Só entram os informes tão novos quanto o do fundo:
    um fundo que parou de entregar não conta."""
    own = reports.get(root)
    if own is None:
        return None, None
    current = [r for r in reports.values() if r.reference >= own.reference]

    def place(values: list[Decimal], mine: Decimal | None) -> FundPlace | None:
        if mine is None:
            return None
        return FundPlace(1 + sum(1 for value in values if value > mine), len(values))

    return (
        place([r.net_worth for r in current if r.net_worth is not None], own.net_worth),
        place(
            [Decimal(r.holders) for r in current if r.holders is not None],
            None if own.holders is None else Decimal(own.holders),
        ),
    )


@dataclass(frozen=True, slots=True)
class MonthlyBook:
    """O informe de um mês, como o fundo entregou."""

    reference: date
    book_value: Decimal
    net_worth: Decimal | None
    holders: int | None


@dataclass(frozen=True, slots=True)
class FundMonth:
    """Um mês do histórico, com os preços na cota de hoje (desdobramentos ajustados)."""

    reference: date
    book_value: Decimal
    price: Decimal | None  # último fechamento do mês
    price_to_book: Decimal | None
    holders: int | None


class FundReportProvider(Protocol):
    def reports(self) -> Mapping[str, FundReport]:
        """Código de 4 letras → informe mais recente; vazio quando a CVM não respondeu."""
        ...

    def histories(self) -> Mapping[str, Sequence[MonthlyBook]]:
        """Código de 4 letras → informes mensais, do mais antigo ao mais novo."""
        ...


def usual_month(reports: Iterable[FundReport]) -> date | None:
    """O mês do informe mais recente da maioria dos fundos: quem está antes dele atrasou."""
    months = Counter(report.reference for report in reports)
    return max(months, key=lambda month: (months[month], month), default=None)


def weighted_vacancy(reference: date, buildings: Iterable[Building]) -> Vacancy | None:
    """`None` sem imóvel pronto para renda, sem área ou com algum imóvel sem a vacância (a
    média do resto pareceria a do fundo)."""
    found = list(buildings)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        area = sum((b.area for b in found), Decimal(0))
        if not found or area <= 0:
            return None
        empty = Decimal(0)
        for building in found:
            if building.vacancy is None:
                return None
            empty += building.area * building.vacancy
        percent = (100 * empty / area).quantize(_CENT, rounding=ROUND_HALF_EVEN)
    return Vacancy(reference, percent, len(found))


def split_ratio(older: MonthlyBook, newer: MonthlyBook) -> Decimal:
    """Por quanto dividir a cota de `older` para comparar com a de `newer`: 10 num
    desdobramento de 1 para 10, 1/10 num grupamento, 1 sem nenhum dos dois."""
    one = Decimal(1)
    if not older.net_worth or not newer.net_worth:
        return one
    if abs(newer.net_worth / older.net_worth - one) > _WORTH_SLACK:
        return one
    change = older.book_value / newer.book_value
    grouped = change < one
    size = one / change if grouped else change
    if size < _MIN_SPLIT:
        return one
    whole = size.quantize(one, rounding=ROUND_HALF_EVEN)
    if abs(size / whole - one) > _SPLIT_SLACK:
        return one
    return one / whole if grouped else whole


def price_to_book_history(
    books: Sequence[MonthlyBook], closes: Mapping[date, Decimal]
) -> list[FundMonth]:
    """Valor patrimonial e P/VP de cada mês. `closes`: primeiro dia do mês → o último
    fechamento dele, no preço da época (o P/VP compara os dois na cota da época)."""
    result: list[FundMonth] = []
    factor = Decimal(1)
    newer: MonthlyBook | None = None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for book in reversed(books):
            if newer is not None:
                factor *= split_ratio(book, newer)
            newer = book
            close = closes.get(book.reference)
            ratio = None if close is None else close / book.book_value
            comparable = ratio is not None and _PLAUSIBLE[0] <= ratio <= _PLAUSIBLE[1]
            result.append(
                FundMonth(
                    reference=book.reference,
                    book_value=book.book_value / factor,
                    price=close / factor if close is not None and comparable else None,
                    price_to_book=ratio.quantize(_THOUSANDTH, rounding=ROUND_HALF_EVEN)
                    if ratio is not None and comparable
                    else None,
                    holders=book.holders,
                )
            )
    return result[::-1]


def average_price_to_book(months: Sequence[FundMonth]) -> Decimal | None:
    known = [m.price_to_book for m in months if m.price_to_book is not None]
    if not known:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return (sum(known, Decimal(0)) / len(known)).quantize(_THOUSANDTH, rounding=ROUND_HALF_EVEN)


def book_change(months: Sequence[FundMonth]) -> Decimal | None:
    """% que o valor patrimonial da cota mudou contra o mesmo mês do ano anterior."""
    if not months:
        return None
    last = months[-1]
    before = next(
        (
            m.book_value
            for m in months
            if (m.reference.year, m.reference.month)
            == (last.reference.year - 1, last.reference.month)
        ),
        None,
    )
    if before is None:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return (100 * (last.book_value / before - 1)).quantize(_CENT, rounding=ROUND_HALF_EVEN)
