"""Aba "Proventos" da planilha da carteira: colunas e o que cada linha quer dizer.

Dois jeitos de informar o valor, como na tela (ADR 0023):
- `valor_por_cota` preenchido: o total é calculado com a posição na data com. A quantidade
  e o total da linha são só para ler; o app compara com o que está salvo para avisar;
- `valor_por_cota` vazio: vale o `total` digitado, com a quantidade opcional.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from carteira.adapters.connectors.base import RowError, normalize_label, parse_date, parse_ticker
from carteira.adapters.connectors.portfolio_sheet.tab import Cells
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money

INCOME_TITLE = "Proventos"
INCOME_COLUMNS = (
    "pagamento",
    "data_com",
    "ticker",
    "tipo",
    "valor_por_cota",
    "quantidade",
    "total",
    "moeda",
    "id",
)
INCOME_REQUIRED = ("pagamento", "ticker", "tipo", "total")
_KINDS = {
    "dividendos": IncomeKind.DIVIDEND,
    "rendimentos": IncomeKind.FII_INCOME,
    "outros": IncomeKind.OTHER,
    **{kind.value: kind for kind in IncomeKind},
}


@dataclass(frozen=True, slots=True)
class SheetIncome:
    """O provento como a pessoa o informa: por cota (sem total) ou pelo total."""

    pay_date: date
    ex_date: date | None
    ticker: str
    kind: IncomeKind
    currency: Currency
    per_share: Decimal | None
    amount: Decimal | None  # `None` em quem é por cota
    quantity: Decimal | None  # idem
    # Lidos da linha por cota, só para avisar que não são usados.
    shown: tuple[Decimal | None, Decimal | None] = field(
        default=(None, None), compare=False, repr=False
    )

    def to_event(self, held: Decimal | None = None, total: Decimal | None = None) -> IncomeEvent:
        """Por cota: com a posição (`held`) e o total já calculados por quem chama."""
        amount = self.amount if self.per_share is None else total
        if amount is None:
            raise RowError("Informe o total ou o valor por cota.")
        return IncomeEvent(
            pay_date=self.pay_date,
            ticker=self.ticker,
            kind=self.kind,
            amount=Money(amount, self.currency),
            ex_date=self.ex_date,
            quantity=self.quantity if self.per_share is None else held,
            per_share=self.per_share,
        )


def typed_income(event: IncomeEvent) -> SheetIncome:
    """O provento salvo no mesmo formato da linha, para comparar os dois."""
    derived = event.per_share is not None
    return SheetIncome(
        pay_date=event.pay_date,
        ex_date=event.ex_date,
        ticker=event.ticker,
        kind=event.kind,
        currency=event.amount.currency,
        per_share=event.per_share,
        amount=None if derived else event.amount.amount,
        quantity=None if derived else event.quantity,
        shown=(event.quantity, event.amount.amount) if derived else (None, None),
    )


def _kind(raw: object) -> IncomeKind:
    try:
        return _KINDS[normalize_label(str(raw))]
    except KeyError:
        raise RowError("Tipo deve ser dividendo, jcp, rendimento ou outro.") from None


def to_income(cells: Cells) -> SheetIncome:
    per_share = cells.optional_decimal("valor_por_cota")
    quantity = cells.optional_decimal("quantidade")
    amount = cells.optional_decimal("total")
    by_share = per_share is not None
    income = SheetIncome(
        pay_date=parse_date(cells.get("pagamento")),
        ex_date=parse_date(cells.get("data_com")) if cells.get("data_com") != "" else None,
        ticker=parse_ticker(cells.get("ticker")),
        kind=_kind(cells.get("tipo")),
        currency=cells.currency(),
        per_share=per_share,
        amount=None if by_share else amount,
        quantity=None if by_share else quantity,
        shown=(quantity, amount) if by_share else (None, None),
    )
    # As regras do domínio (datas, sinais) valem já na leitura; o total por cota ainda não
    # existe, então a conferência usa 1.
    income.to_event(held=Decimal(1), total=Decimal(1))
    return income
