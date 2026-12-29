# irrf-002: Saldo de IRRF no fim do ano vai para a declaração

- Fonte: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, § 7º; Ajuda do programa IRPF 2026, Demonstrativo de Renda Variável, linha "IR fonte (Lei nº 11.033/2004)" a compensar (o corte de dezembro vem do programa; a lei não traz esse corte)
- Vigência aplicável: Desde 2005.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_withholding_left_does_not_cross_the_year

## Entrada

| data       | operação | ativo | valor        | resultado             |
| ---------- | -------- | ----- | ------------ | --------------------- |
| 02/12/2026 | venda    | ETF   | R$ 40.000,00 | resultado R$ 0,00     |
| 13/01/2027 | venda    | ação  | R$ 30.000,00 | resultado R$ 1.000,00 |

## Cálculo

1. Dezembro: sobra R$ 2,00 de IRRF → declaração de ajuste.
2. Janeiro: só o IRRF do mês (R$ 1,50) abate: R$ 150,00 − R$ 1,50 = R$ 148,50.

## Esperado

- Janeiro: DARF R$ 148,50.
