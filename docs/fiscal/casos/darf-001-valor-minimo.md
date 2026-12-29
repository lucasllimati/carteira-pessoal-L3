# darf-001: DARF abaixo de R$ 10 soma-se ao dos meses seguintes

- Fonte: [Lei 9.430/1996](https://www.planalto.gov.br/ccivil_03/leis/l9430.htm), art. 68, caput e § 1º
- Vigência aplicável: Desde 1997.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_darf_below_the_minimum_is_added_to_the_next_month

## Entrada

| data       | operação | ativo | valor        | resultado          |
| ---------- | -------- | ----- | ------------ | ------------------ |
| 09/09/2026 | venda    | ação  | R$ 21.000,00 | resultado R$ 50,00 |
| 07/10/2026 | venda    | ação  | R$ 22.000,00 | resultado R$ 40,00 |

## Cálculo

1. Setembro: R$ 7,50 − IRRF R$ 1,05 = R$ 6,45 < R$ 10,00 → não paga, vai para o próximo mês.
2. Outubro: R$ 6,00 − IRRF R$ 1,10 + R$ 6,45 = R$ 11,35 ≥ R$ 10,00 → paga.

## Esperado

- Outubro: DARF R$ 11,35, com vencimento em 30/11/2026 (último dia útil de novembro).
