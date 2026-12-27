"""Extrato de Movimentação da B3: compras, vendas, eventos e renda fixa.

Planilhas sintéticas que imitam a estrutura do extrato (inclusive a coluna extra
"Ticket" de planilhas montadas à mão e a ordem crescente ou decrescente das linhas).
Nenhum dado real.
"""

import io
from datetime import date
from decimal import Decimal

from openpyxl import Workbook

from carteira.adapters.connectors.b3_movimentacao.parser import parse_b3_movimentacao
from carteira.domain.holdings import HoldingEntryKind
from carteira.domain.income import IncomeKind
from carteira.domain.ledger import CorporateEventKind, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.rights import RightsMoveKind

HEADER = [
    "Entrada/Saída",
    "Data",
    "Movimentação",
    "Produto",
    "Instituição",
    "Quantidade",
    "Preço unitário",
    "Valor da Operação",
]
BROKER = "CORRETORA EXEMPLO S.A."
LIQ = "Transferência - Liquidação"


def xlsx(*rows: list[object], header: list[str] | None = None) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(header if header is not None else HEADER)
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def test_settlements_become_buys_and_sells_at_the_settlement_date() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Debito", "20/03/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 40, 11.5, 460, "ITSA4"],
            ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 10.25, 1025, "ITSA4"],
            header=[*HEADER, "Ticket"],
        )
    )

    assert result.errors == []
    assert [
        (t.trade_date, t.ticker, t.side, t.quantity, t.unit_price, t.fees) for t in result.trades
    ] == [
        (date(2026, 3, 20), "ITSA4", TradeSide.SELL, Decimal(40), brl("11.5"), brl("0")),
        (date(2026, 1, 12), "ITSA4", TradeSide.BUY, Decimal(100), brl("10.25"), brl("0")),
    ]
    assert result.trade_lines == [2, 3]
    assert [t.institution for t in result.trades] == [BROKER, BROKER]


def test_lending_out_and_back_does_not_change_the_quantity() -> None:
    # Aluguel de ações: a saída vem sem preço e a volta vem com preço, logo depois de
    # uma linha "Empréstimo" da mesma quantidade. Nenhuma das duas é negócio.
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "05/01/2026", LIQ, "BBAS3 - BANCO DO BRASIL", BROKER, 100, 25, 2500],
            ["Debito", "10/02/2026", LIQ, "BBAS3 - BANCO DO BRASIL", BROKER, 100, "-", "-"],
            [
                "Credito",
                "10/02/2026",
                "Empréstimo",
                "BBAS3 - BANCO DO BRASIL",
                BROKER,
                100,
                "-",
                "-",
            ],
            [
                "Credito",
                "10/02/2026",
                "Transferência",
                "BBAS3 - BANCO DO BRASIL",
                BROKER,
                100,
                "-",
                "-",
            ],
            [
                "Debito",
                "10/02/2026",
                "Transferência",
                "BBAS3 - BANCO DO BRASIL",
                BROKER,
                100,
                "-",
                "-",
            ],
            [
                "Credito",
                "02/03/2026",
                "Empréstimo",
                "BBAS3 - BANCO DO BRASIL",
                BROKER,
                100,
                "-",
                0.06,
            ],
            ["Credito", "03/03/2026", LIQ, "BBAS3 - BANCO DO BRASIL", BROKER, 100, 27.1, 2710],
            ["Credito", "10/03/2026", LIQ, "BBAS3 - BANCO DO BRASIL", BROKER, 100, 27.5, 2750],
        )
    )

    assert result.errors == []
    assert [(t.trade_date, t.quantity) for t in result.trades] == [
        (date(2026, 1, 5), Decimal(100)),
        (date(2026, 3, 10), Decimal(100)),  # compra de verdade, sem empréstimo antes
    ]
    assert result.skipped["Empréstimo"] == 2
    assert result.skipped["Transferência"] == 2
    assert result.skipped["Ações emprestadas (saída e volta)"] == 2


def test_corporate_events_follow_the_statement_quantities() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "10/04/2026", "Desdobro", "ITSA4 - ITAUSA", BROKER, 900, "-", "-"],
            ["Credito", "11/04/2026", "Grupamento", "MGLU3 - MAGAZINE LUIZA", BROKER, 7, "-", "-"],
            ["Credito", "11/04/2026", "Grupamento", "MGLU3 - MAGAZINE LUIZA", "OUTRA", 3, "-", "-"],
            [
                "Credito",
                "12/04/2026",
                "Bonificação em Ativos",
                "ITSA4 - ITAUSA",
                BROKER,
                2.5,
                "-",
                "-",
            ],
            ["Credito", "13/04/2026", "Atualização", "XPML11 - XP MALLS FII", BROKER, 7, "-", "-"],
        )
    )

    assert result.errors == []
    assert [(e.event_date, e.ticker, e.kind, e.quantity, e.unit_cost) for e in result.events] == [
        (date(2026, 4, 10), "ITSA4", CorporateEventKind.SPLIT, Decimal(900), None),
        (date(2026, 4, 11), "MGLU3", CorporateEventKind.REVERSE_SPLIT, Decimal(10), None),
        (date(2026, 4, 12), "ITSA4", CorporateEventKind.BONUS, Decimal("2.5"), None),
        (date(2026, 4, 13), "XPML11", CorporateEventKind.SUBSCRIPTION, Decimal(7), None),
    ]
    assert result.event_lines == [2, 3, 5, 6]
    assert all(event.cost_pending for event in result.events[2:])


def test_fraction_auction_is_a_sale_and_the_fraction_row_is_informative() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Debito", "14/04/2026", "Fração em Ativos", "ITSA4 - ITAUSA", BROKER, 0.5, "-", "-"],
            [
                "Credito",
                "20/04/2026",
                "Leilão de Fração",
                "ITSA4 - ITAUSA",
                BROKER,
                0.5,
                9.87,
                4.94,
            ],
        )
    )

    assert result.errors == []
    assert [(t.trade_date, t.side, t.quantity, t.unit_price) for t in result.trades] == [
        (date(2026, 4, 20), TradeSide.SELL, Decimal("0.5"), brl("9.87"))
    ]
    assert result.skipped["Fração em Ativos"] == 1


def test_subscription_rights_and_receipts_become_rights_moves() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            [
                "Credito",
                "01/02/2026",
                "Direito de Subscrição",
                "XPML12 - XP MALLS",
                BROKER,
                3,
                "-",
                "-",
            ],
            ["Credito", "03/02/2026", LIQ, "XPML12 - XP MALLS", BROKER, 2, 1.5, 3],
            [
                "Debito",
                "05/02/2026",
                "Direitos de Subscrição - Exercido",
                "XPML12 - XP MALLS",
                BROKER,
                5,
                "-",
                "-",
            ],
            [
                "Credito",
                "06/02/2026",
                "Recibo de Subscrição",
                "XPML13 - XP MALLS",
                BROKER,
                5,
                "-",
                "-",
            ],
        )
    )

    assert result.errors == []
    assert result.trades == []
    assert result.events == []
    assert [(m.day.day, m.ticker, m.kind, m.quantity, m.unit_price) for m in result.rights] == [
        (1, "XPML12", RightsMoveKind.RECEIVED, Decimal(3), None),
        (3, "XPML12", RightsMoveKind.BOUGHT, Decimal(2), brl("1.5")),
        (5, "XPML12", RightsMoveKind.EXERCISED, Decimal(5), None),
        (6, "XPML13", RightsMoveKind.RECEIPT, Decimal(5), None),
    ]
    assert "Direitos e recibos de subscrição" not in result.skipped


def test_rights_sales_lapses_and_unknown_rights_lines() -> None:
    def row(direction: str, movement: str, qty: object, price: object = "-") -> list[object]:
        return [direction, "10/03/2026", movement, "ABCB1 - BANCO ABC", BROKER, qty, price, "-"]

    result = parse_b3_movimentacao(
        xlsx(
            row("Debito", "Cessão de Direitos", 4, 0.8),
            row("Debito", LIQ, 1, 0.9),
            row("Debito", "Direitos de Subscrição - Não Exercido", 2),
            row("Debito", "Cessão de Direitos - Solicitada", 4),
            row("Debito", LIQ, 3),
            row("Credito", "Transferência", 5),
            ["Debito", "11/03/2026", "Atualização", "ABCB9 - BANCO ABC", BROKER, 6, "-", "-"],
        )
    )

    assert result.errors == []
    assert [(m.kind, m.quantity, m.unit_price) for m in result.rights] == [
        (RightsMoveKind.SOLD, Decimal(4), brl("0.8")),
        (RightsMoveKind.SOLD, Decimal(1), brl("0.9")),
        (RightsMoveKind.LAPSED, Decimal(2), None),
        (RightsMoveKind.CONVERTED, Decimal(6), None),
    ]
    assert result.skipped["Direitos e recibos de subscrição"] == 3


def test_fixed_income_rows_become_holding_movements() -> None:
    cdb = "CDB - CDB0000EXEMPLO - BANCO EXEMPLO S/A"
    tesouro = "Tesouro Prefixado 2029"
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "02/01/2025", "APLICAÇÃO", cdb, BROKER, 1, 1000, 1000],
            ["Debito", "02/01/2026", "VENCIMENTO", cdb, BROKER, 1, 1105.3, 1105.3],
            ["Credito", "03/01/2026", "Compra", tesouro, BROKER, 0.42, 700, 294],
            ["Credito", "04/01/2026", "Transferencia", tesouro, "OUTRA", 0.42, "-", "-"],
            ["Debito", "05/06/2026", "Resgate", tesouro, BROKER, 0.42, 720, 302.4],
            ["Debito", "06/06/2026", "RESGATE ANTECIPADO/", cdb, BROKER, 1, 1, 1],
            ["Debito", "07/06/2026", "VENCIMENTO", cdb, BROKER, 1, 0, 0],
        )
    )

    assert result.errors == []
    assert [
        (m.product, m.asset_class, m.entry.entry_date, m.entry.kind, m.entry.amount)
        for m in result.fixed_income
    ] == [
        (cdb, AssetClass.RENDA_FIXA, date(2025, 1, 2), HoldingEntryKind.DEPOSIT, brl("1000")),
        (cdb, AssetClass.RENDA_FIXA, date(2026, 1, 2), HoldingEntryKind.WITHDRAWAL, brl("1105.3")),
        (tesouro, AssetClass.TESOURO, date(2026, 1, 3), HoldingEntryKind.DEPOSIT, brl("294")),
        (tesouro, AssetClass.TESOURO, date(2026, 6, 5), HoldingEntryKind.WITHDRAWAL, brl("302.4")),
        (cdb, AssetClass.RENDA_FIXA, date(2026, 6, 6), HoldingEntryKind.WITHDRAWAL, brl("1")),
        (cdb, AssetClass.RENDA_FIXA, date(2026, 6, 7), HoldingEntryKind.CLOSE, brl("0")),
    ]
    assert result.skipped["Transferencia"] == 1


def test_income_debits_are_ignored_and_transferred_income_counts() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Debito", "13/01/2026", "Dividendo", "ITSA4 - ITAUSA", BROKER, 100, 0.25, 25],
            [
                "Credito",
                "15/01/2026",
                "Dividendo - Transferido",
                "ITSA4 - ITAUSA",
                BROKER,
                100,
                0.1,
                10,
            ],
        )
    )

    assert result.errors == []
    assert [e.amount.amount for e in result.income] == [Decimal(10)]


def test_bad_rows_are_line_errors_and_the_rest_is_read() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, "0,123456789012", 10, 1],
            ["Credito", "12/01/2026", "Desdobro", "ITSA4 - ITAUSA", BROKER, "-", "-", "-"],
            ["Credito", "12/01/2026", "Leilão de Fração", "ITSA4 - ITAUSA", BROKER, 0.5, "-", "-"],
            ["Credito", "13/01/2026", "APLICAÇÃO", "CDB - X", BROKER, 1, "-", "-"],
            ["Credito", "14/01/2026", LIQ, "BBAS3 - BB", BROKER, 1, 30, 30],
        )
    )

    assert [error.line for error in result.errors] == [2, 3, 4, 5]
    assert [trade.ticker for trade in result.trades] == ["BBAS3"]


def test_a_real_buy_before_the_lending_return_stays_a_buy() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "05/01/2026", LIQ, "BBAS3 - BB", BROKER, 100, 25, 2500],
            ["Debito", "10/02/2026", LIQ, "BBAS3 - BB", BROKER, 100, "-", "-"],
            ["Credito", "10/02/2026", "Empréstimo", "BBAS3 - BB", BROKER, 100, "-", "-"],
            ["Credito", "20/02/2026", LIQ, "BBAS3 - BB", BROKER, 100, 26, 2600],
            ["Credito", "02/03/2026", "Empréstimo", "BBAS3 - BB", BROKER, 100, "-", "-"],
            ["Credito", "03/03/2026", LIQ, "BBAS3 - BB", BROKER, 100, 27, 2700],
        )
    )

    assert [t.trade_date for t in result.trades] == [date(2026, 1, 5), date(2026, 2, 20)]


def test_lending_pairing_stays_fast_on_a_hostile_statement() -> None:
    # Milhares de saídas, créditos e empréstimos no mesmo ativo e quantidade: o
    # pareamento antigo era cúbico nisso. Agora é por índice e busca binária.
    from datetime import timedelta  # noqa: PLC0415

    from carteira.adapters.connectors.b3_movimentacao import parser  # noqa: PLC0415

    start = date(2021, 1, 1)
    rows = []
    for i in range(3000):
        day = start + timedelta(days=i)
        common = {"label": "x", "product": "BBAS3", "ticker": "BBAS3", "quantity": Decimal(1)}
        rows.append(
            parser._Row(
                line=3 * i,
                credit=False,
                day=day,
                movement="transferencia - liquidacao",
                price=None,
                value=None,
                **common,
            )
        )
        rows.append(
            parser._Row(
                line=3 * i + 1,
                credit=True,
                day=day,
                movement="emprestimo",
                price=None,
                value=None,
                **common,
            )
        )
        rows.append(
            parser._Row(
                line=3 * i + 2,
                credit=True,
                day=day,
                movement="transferencia - liquidacao",
                price=Decimal(1),
                value=None,
                **common,
            )
        )

    returns, still_out = parser._lending_returns(rows)

    assert len(returns) == 3000
    assert still_out == []


def test_fixed_income_direction_comes_from_entrada_saida() -> None:
    cdb = "CDB - CDB0000EXEMPLO - BANCO EXEMPLO S/A"
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "02/01/2025", "COMPRA / VENDA", cdb, BROKER, 1, 1000, 1000],
            ["Debito", "02/06/2025", "COMPRA / VENDA", cdb, BROKER, 1, 1050, 1050],
            ["Debito", "03/06/2025", "APLICAÇÃO", cdb, BROKER, 1, 10, 10],
        )
    )

    assert [(m.entry.kind, m.entry.amount) for m in result.fixed_income] == [
        (HoldingEntryKind.DEPOSIT, brl("1000")),
        (HoldingEntryKind.WITHDRAWAL, brl("1050")),
    ]
    assert [error.line for error in result.errors] == [4]  # aplicação em débito: não é esperado


def test_reverse_split_with_a_bad_line_is_dropped_whole() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "11/04/2026", "Grupamento", "MGLU3 - MAGAZINE LUIZA", BROKER, 7, "-", "-"],
            [
                "Credito",
                "11/04/2026",
                "Grupamento",
                "MGLU3 - MAGAZINE LUIZA",
                "OUTRA",
                "-",
                "-",
                "-",
            ],
        )
    )

    assert result.events == []
    assert result.event_lines == []
    assert {error.line for error in result.errors} == {2, 3}


def test_infinite_or_huge_numeric_cells_are_line_errors() -> None:
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, float("inf"), 10, 10],
            ["Credito", "12/01/2026", LIQ, "BBAS3 - BB", BROKER, 10**30, 10, 10],
            ["Credito", "13/01/2026", LIQ, "PETR4 - PETROBRAS", BROKER, 1, 30, 30],
        )
    )

    assert sorted(error.line for error in result.errors) == [2, 3]
    assert [trade.ticker for trade in result.trades] == ["PETR4"]


def test_invisible_characters_do_not_create_a_second_product() -> None:
    plain = "Tesouro Selic 2029"
    sneaky = "Tesouro" + chr(0x200B) + " Selic 2029" + chr(0x202E)
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "02/01/2026", "Compra", plain, BROKER, 1, 100, 100],
            ["Credito", "03/01/2026", "Compra", sneaky, BROKER, 1, 100, 100],
        )
    )

    assert {m.product for m in result.fixed_income} == {plain}


def test_a_reimbursement_of_lent_shares_is_income_of_that_asset() -> None:
    itau = "ITSA4 - ITAUSA"
    result = parse_b3_movimentacao(
        xlsx(
            ["Credito", "02/03/2026", "Reembolso", itau, BROKER, 60, 0.5, 30],
            ["Credito", "02/03/2026", "Reembolso - Juros", itau, BROKER, 60, 0.1, 6],
            ["Credito", "02/03/2026", "Reembolso", itau, BROKER, 60, "-", "-"],
            ["Credito", "02/03/2026", "Reembolso", "SEM CODIGO", BROKER, 60, 0.5, 30],
            ["Debito", "02/03/2026", "Reembolso", itau, BROKER, 60, 0.5, 30],
        )
    )

    assert result.errors == []
    assert [(e.ticker, e.kind, e.amount, e.reimbursement) for e in result.income] == [
        ("ITSA4", IncomeKind.OTHER, brl("30"), True),
        ("ITSA4", IncomeKind.JCP, brl("6"), True),
    ]
    # Sem valor, sem código ou pago por quem tomou emprestado: só contados.
    assert sum(result.skipped.values()) == 3


def test_the_misspelled_exercise_of_the_real_statement_counts() -> None:
    """A B3 escreve "Excercído" em parte das linhas dos extratos."""
    label = "Direitos de Subscrição - Excercído"
    result = parse_b3_movimentacao(
        xlsx(["Debito", "05/02/2026", label, "XPML12 - XP MALLS", BROKER, 5, "-", "-"])
    )

    assert [(m.ticker, m.kind) for m in result.rights] == [("XPML12", RightsMoveKind.EXERCISED)]
    assert result.skipped == {}


def exits(*rows: list[object]) -> list[tuple[date, str, Decimal]]:
    return [(o.day, o.ticker, o.quantity) for o in parse_b3_movimentacao(xlsx(*rows)).loans]


def test_a_loan_that_did_not_come_back_in_the_file_is_kept_apart() -> None:
    out = ["Debito", "10/02/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, "-", "-"]
    lent = [(date(2026, 2, 10), "ITSA4", Decimal(100))]
    priced = ["Credito", "20/03/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 11, 1100]
    loan = ["Credito", "19/03/2026", "Empréstimo", "ITSA4 - ITAUSA", BROKER, 100, "-", "-"]
    free = ["Credito", "20/03/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, "-", "-"]

    assert exits(out) == lent
    assert exits(out, priced) == lent  # sem a linha "Empréstimo", só a pessoa sabe
    assert exits(out, loan, priced) == []
    assert exits(out, free) == []
    assert exits(["Debito", "10/02/2026", LIQ, "HGLG12 - CSHG", BROKER, 5, "-", "-"]) == []
