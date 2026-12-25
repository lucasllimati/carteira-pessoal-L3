"""Os ganhos das telas fecham entre si (D17): mês a mês, por ativo e na posição.

Carteiras sorteadas, sempre sintéticas. O que separa um número do outro é só o que está
escrito aqui, e é isso que a tela explica em "Por que difere do resultado lá em cima".
"""

from datetime import date, timedelta
from decimal import Decimal, localcontext

from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Trade,
    TradeSide,
)
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.contribution import contributions
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.portfolio.returns import cash_flows, monthly_gains, yearly_gains
from carteira.domain.portfolio.value_history import value_series

BRL = Currency.BRL
START = date(2025, 11, 3)
DAYS = [START + timedelta(days=n) for n in range(90)]
END = DAYS[-1]
TICKERS = ("ITSA4", "BBAS3")
_ZERO = Decimal(0)
_EXACT = Decimal("1E-20")  # sobra só o arredondamento do preço médio (34 dígitos)

cents = st.integers(min_value=100, max_value=5000).map(lambda n: Decimal(n) / 100)
moves = st.lists(
    st.tuples(
        st.integers(min_value=0, max_value=89),
        st.sampled_from(TICKERS),
        st.sampled_from(("buy", "buy", "sell", "bonus", "subscription", "income")),
        st.integers(min_value=1, max_value=50),
        cents,
    ),
    min_size=1,
    max_size=14,
)
closes = st.fixed_dictionaries({t: st.lists(cents, min_size=90, max_size=90) for t in TICKERS})


def brl(value: Decimal) -> Money:
    return Money(value, BRL)


def ledger(
    drawn: list[tuple[int, str, str, int, Decimal]],
) -> tuple[list[LedgerEntry], list[IncomeEvent]]:
    """Só o que o app aceita: venda até o que havia na véspera, evento com posição."""
    entries: list[LedgerEntry] = []
    income: list[IncomeEvent] = []
    held = dict.fromkeys(TICKERS, 0)
    last: dict[str, int] = {}
    for offset, ticker, kind, quantity, price in sorted(drawn, key=lambda m: m[0]):
        day = DAYS[offset]
        if kind == "income":
            income.append(
                IncomeEvent(
                    pay_date=day,
                    ticker=ticker,
                    kind=IncomeKind.DIVIDEND,
                    amount=brl(price),
                    quantity=None,
                )
            )
            continue
        if kind != "buy" and (held[ticker] == 0 or last[ticker] == offset):
            continue
        if kind in {"buy", "sell"}:
            traded = quantity if kind == "buy" else min(quantity, held[ticker])
            held[ticker] += traded if kind == "buy" else -traded
            entries.append(
                Trade(
                    trade_date=day,
                    ticker=ticker,
                    side=TradeSide(kind),
                    quantity=Decimal(traded),
                    unit_price=brl(price),
                    fees=brl(Decimal("0.35")),
                )
            )
        else:
            held[ticker] += quantity
            entries.append(
                CorporateEvent(
                    event_date=day,
                    ticker=ticker,
                    kind=CorporateEventKind(kind),
                    quantity=Decimal(quantity),
                    currency=BRL,
                    unit_cost=brl(price),
                )
            )
        last[ticker] = offset
    return entries, income


@given(moves, closes)
def test_every_gain_on_screen_reconciles(
    drawn: list[tuple[int, str, str, int, Decimal]], prices: dict[str, list[Decimal]]
) -> None:
    entries, income = ledger(drawn)
    by_day = {t: dict(zip(DAYS, prices[t], strict=True)) for t in TICKERS}
    points = value_series(entries, by_day, DAYS, currency=BRL, income=income)
    flows = cash_flows(entries, BRL, lambda _ticker: True)
    state = build_portfolio(entries)

    monthly = monthly_gains(points, flows)
    by_asset = contributions(entries, by_day, start=None, end=END, currency=BRL, income=income)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        months = sum((m.gain for m in monthly), _ZERO)
        years = sum((y.gain for y in yearly_gains(points, flows)), _ZERO)
        assets = sum((c.gain.amount for c in by_asset), _ZERO)
        on_paper = points[-1].gain.amount
        realized = sum((s.profit.amount for s in state.realized), _ZERO)
        received = sum((e.amount.amount for e in income), _ZERO)
        # Bonificação com custo declarado sobe o custo sem sair dinheiro do bolso.
        bonus_cost = sum(
            (
                e.added_cost.amount
                for e in entries
                if isinstance(e, CorporateEvent) and e.kind is CorporateEventKind.BONUS
            ),
            _ZERO,
        )
        whole = on_paper + realized + received + bonus_cost

        # A série começa no fechamento do primeiro dia com valor: o que veio até ali fica fora.
        first = next((p for p in points if p.market_value.amount > 0), None)
        before = _ZERO
        if first is not None:
            paid = sum((f.buys - f.sales for d, f in flows.items() if d <= first.point_date), _ZERO)
            before = first.market_value.amount - paid + first.income.amount

        assert years == months
        assert abs(assets - whole) < _EXACT
        if first is not None:
            assert abs(months - (whole - before)) < _EXACT
