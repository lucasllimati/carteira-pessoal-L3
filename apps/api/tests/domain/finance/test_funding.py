"""De onde saiu o dinheiro: a ordem, a escolha, o guardado e os meses vizinhos."""

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from carteira.domain.finance.funding import Flow, Piece, allocate, default_rank, income_group, net

NAMES: dict[uuid.UUID | None, str] = {None: "-"}


def piece(name: str, amount: str, day: int = 1) -> Piece:
    key = uuid.uuid5(uuid.NAMESPACE_OID, name)
    NAMES[key] = name
    return Piece(key, key, date(2026, 12, day), Decimal(amount))


def told(flows: list[Flow]) -> list[tuple[str, str, str]]:
    return [
        (
            NAMES[f.source_id] if f.source_id else f.source.value,
            NAMES[f.target_id] if f.target_id else f.target.value,
            str(f.amount),
        )
        for f in flows
    ]


def test_in_order_salary_first_and_profits_complete() -> None:
    salary, profits = piece("salário", "1000"), piece("lucros", "500")
    rent, market = piece("aluguel", "800"), piece("mercado", "300")
    box = piece("caixinha", "350")
    pieces = [salary, profits, rent, market, box]
    flows = allocate(
        {p.id for p in pieces}, [salary, profits], [], [rent, market], stored=[box], chosen={}
    )
    assert told(flows) == [
        ("salário", "aluguel", "800"),
        ("salário", "mercado", "200"),
        ("lucros", "mercado", "100"),
        ("lucros", "caixinha", "350"),
        ("lucros", "left", "50"),
    ]


def test_the_choice_wins_and_what_is_missing_follows_the_order() -> None:
    salary, profits, back = piece("salário", "100"), piece("lucros", "50"), piece("resgate", "20")
    rent, market = piece("aluguel", "60"), piece("mercado", "130")
    pieces = [salary, profits, back, rent, market]
    flows = allocate(
        {p.id for p in pieces},
        [salary, profits],
        [back],
        [rent, market],
        stored=[],
        chosen={rent.id: profits.id},
    )
    assert told(flows) == [
        ("lucros", "aluguel", "50"),
        ("resgate", "aluguel", "10"),
        ("resgate", "mercado", "10"),
        ("salário", "mercado", "100"),
        ("before", "mercado", "20"),
    ]
    assert [f.chosen for f in flows] == [True, False, False, False, False]


def test_the_withdrawal_pays_its_match_unless_the_person_said_otherwise() -> None:
    salary, back = piece("salário", "100"), piece("resgate", "40")
    market, hair = piece("mercado", "70", day=1), piece("cabeleireiro", "40", day=9)
    pieces = [salary, back, market, hair]
    month, hint = {p.id for p in pieces}, {hair.id: back.id}

    def run(chosen: dict[uuid.UUID, uuid.UUID]) -> list[tuple[str, str, str]]:
        return told(
            allocate(month, [salary], [back], [market, hair], stored=[], chosen=chosen, hinted=hint)
        )

    assert run({}) == [
        ("resgate", "cabeleireiro", "40"),
        ("salário", "mercado", "70"),
        ("salário", "left", "30"),
    ]
    assert run({hair.id: salary.id}) == [
        ("salário", "cabeleireiro", "40"),
        ("resgate", "mercado", "40"),
        ("salário", "mercado", "30"),
        ("salário", "left", "30"),
    ]


def test_neighbour_months_only_count_when_chosen_and_both_sides_agree() -> None:
    old, salary = piece("salário velho", "100"), piece("salário", "100")
    rent, later = piece("aluguel", "70"), piece("conta de janeiro", "40")
    chosen = {rent.id: old.id, later.id: salary.id}
    flows = allocate(
        {salary.id, rent.id}, [old, salary], [], [rent, later], stored=[], chosen=chosen
    )
    assert told(flows) == [
        ("salário velho", "aluguel", "70"),
        ("salário", "conta de janeiro", "40"),
        ("salário", "left", "60"),
    ]
    assert [f.source.value for f in flows] == ["before", "income", "income"]
    by_side: dict[str, Decimal] = defaultdict(Decimal)
    for flow in flows:
        by_side[flow.target.value] += flow.amount
    assert by_side == {"expense": Decimal(70), "left": Decimal(100)}


def test_a_refund_lowers_its_own_category() -> None:
    category = uuid.uuid4()
    rows = [
        Piece(uuid.uuid4(), category, date(2026, 12, day), Decimal(value))
        for day, value in ((1, "30"), (2, "50"), (3, "-40"))
    ]
    assert [p.amount for p in net(rows)] == [Decimal(40)]
    assert net([rows[2]]) == []


def test_the_order_of_who_did_not_touch_it() -> None:
    ranked = ["Reembolsos", "Salário", "Pró-labore", "Freelas", None, "Lucros da empresa"]
    ranked.append("Rendimentos")  # reinvestido: só paga se faltar o resto
    mixed = [ranked[i] for i in (6, 5, 1, 4, 0, 2, 3)]
    assert sorted(mixed, key=default_rank) == ranked


def test_income_groups_come_from_the_category_name() -> None:
    names = {
        "Pró-labore": "main",
        "13º, férias e bônus": "main",
        "Lucros e dividendos da empresa": "profit",
        "Rendimentos": "yield",
        "Dividendos": "yield",
        "Dívidas recebidas": "other",
        None: "other",
    }
    assert {name: income_group(name).value for name in names} == names
