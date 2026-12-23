"""Vizinhos mais próximos de um valor, para o pareamento guloso das Finanças (sem I/O).

O pareamento "os pares mais próximos primeiro, um para um" (previsão e gasto em
`forecast.match_realized`, ocorrência e lançamento em `recurring.match_arrived`) não precisa
montar todos os pares: cada item só precisa dos `k` candidatos mais perto dele, onde `k` é a
quantidade de itens que disputam os mesmos candidatos, porque os outros tomam no máximo um
candidato cada. O resultado é o mesmo e o custo deixa de ser o produto das duas listas.

Para ser o mesmo mesmo nos empates, os candidatos saem na ordem (distância, posição): entre
valores iguais, a menor posição primeiro, dos dois lados do alvo.
"""

import heapq
from bisect import bisect_left
from collections.abc import Iterator
from decimal import Decimal
from itertools import islice, takewhile


def _below(
    amounts: list[Decimal], indexes: list[int], target: Decimal
) -> Iterator[tuple[Decimal, int]]:
    """Os valores abaixo do alvo, do mais perto ao mais longe. Em cada valor repetido as
    posições saem em ordem crescente (andar de trás para frente as daria ao contrário)."""
    end = bisect_left(amounts, target)
    while end > 0:
        value = amounts[end - 1]
        start = bisect_left(amounts, value, 0, end)
        for p in range(start, end):
            yield target - value, indexes[p]
        end = start


def _above(
    amounts: list[Decimal], indexes: list[int], target: Decimal
) -> Iterator[tuple[Decimal, int]]:
    """Os valores do alvo para cima (o próprio alvo entra aqui), do mais perto ao mais longe."""
    for p in range(bisect_left(amounts, target), len(amounts)):
        yield amounts[p] - target, indexes[p]


def nearest(
    amounts: list[Decimal], indexes: list[int], target: Decimal, reach: Decimal, k: int
) -> list[tuple[Decimal, int]]:
    """Até `k` candidatos a `reach` de `target`, do mais perto ao mais longe (empate: o de
    menor posição). `amounts` está em ordem crescente e `indexes` acompanha cada valor, com as
    posições crescendo dentro de valores iguais (é o que sai de ordenar pares (valor,
    posição)). Anda para os dois lados a partir de onde `target` entraria, sem varrer o resto."""
    merged = heapq.merge(_below(amounts, indexes, target), _above(amounts, indexes, target))
    return list(islice(takewhile(lambda pick: pick[0] <= reach, merged), k))
