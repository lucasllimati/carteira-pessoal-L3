"""Onde a pessoa escolheu diferente do que a regra diz: a regra pode estar velha.

Olha os últimos `MONTHS` meses, só leitura. Compara a categoria escolhida à mão com a da regra
que valeria no lançamento e junta por (regra, categoria escolhida). Uma vez só pode ser
exceção: aparece a partir de `MIN_TIMES`, e só se é mais do que as vezes em que ela concordou.
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date

from carteira.application.finance.categorize import rules
from carteira.application.finance.context import DESCRIPTION, Finance
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.rules import Rule, pick
from carteira.domain.finance.text import normalize

MONTHS = 12
MIN_TIMES = 2


@dataclass(frozen=True, slots=True)
class Difference:
    rule: Rule
    category_id: uuid.UUID  # a que a pessoa vem escolhendo
    times: int


def differences(fin: Finance, today: date) -> list[Difference]:
    current = rules(fin)
    if not current:
        return []
    by_id = {rule.id: rule for rule in current}
    neutral = {c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral}
    chosen: Counter[tuple[uuid.UUID, uuid.UUID]] = Counter()
    start = YearMonth.from_date(today).shift(1 - MONTHS).first_day()
    for row in fin.repo.transactions(fin.user_id, start=start, end=today):
        # "Dinheiro meu" diz o que aquele lançamento foi, não que a regra está errada.
        if row.category_source != "manual" or row.category_id is None or row.category_id in neutral:
            continue
        text = normalize(fin.open(DESCRIPTION, row.description))
        if (rule := pick(current, text, row.account_id, row.amount)) is not None:
            chosen[rule.id, row.category_id] += 1
    found = [
        Difference(by_id[rule_id], category, times)
        for (rule_id, category), times in chosen.items()
        if category != by_id[rule_id].category_id
        and times >= MIN_TIMES
        and times > chosen[rule_id, by_id[rule_id].category_id]
    ]
    return sorted(found, key=lambda d: (-d.times, d.rule.pattern))
