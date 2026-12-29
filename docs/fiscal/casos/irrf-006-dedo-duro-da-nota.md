# irrf-006: Venda com nota usa o IRRF impresso nela

- Fonte: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, caput, I e II, e §§ 1º e 7º (retenção de 0,005%, que se compensa com o imposto mensal); IN RFB 1.585/2015, arts. 57 e 63; Perguntas e Respostas IRPF 2026, pergunta 706 (texto lido no PDF oficial em 05/12/2026).
- Vigência aplicável: a retenção do dia do pregão. A nota mostra o que a corretora reteve; a estimativa só serve para quando não há esse número.
- Decisão do dono em 05/12/2026: usar o valor da nota, repartido entre as vendas dela pelo valor (fechando no centavo); venda sem nota continua estimada. Nota com ação e FII não precisa de separação à parte: o IRRF do mês já abate só o imposto das operações comuns (caso irrf-005).
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_the_withholding_printed_on_the_note_replaces_the_estimate_of_that_sale, ::test_the_waiver_for_sales_without_a_note_still_looks_at_the_whole_month e ::test_the_month_says_where_its_withholding_came_from; `apps/api/tests/domain/test_brokerage.py`::test_the_withholding_of_a_note_is_shared_by_its_sales_only; `apps/api/tests/api/test_brokerage_notes_routes.py`::test_lines_the_exchange_joined_add_up_their_withholding

## Entrada

| data       | operação | ativo        | valor        | nota aplicada | IRRF impresso na nota |
| ---------- | -------- | ------------ | ------------ | ------------- | --------------------- |
| 10/06/2026 | venda    | ITSA4 (ação) | R$ 550,00    | sim           | R$ 0,02               |
| 11/06/2026 | venda    | PETR4 (ação) | R$ 40.000,00 | não           | —                     |

## Cálculo

1. Venda com nota: vale o IRRF impresso, R$ 0,02.
2. Venda sem nota: 0,005% × R$ 40.000,00 = R$ 2,00. A soma do mês (0,005% × R$ 40.550,00 = R$ 2,0275) passa de R$ 1,00, então a estimativa não é dispensada.
3. IRRF do mês: R$ 0,02 + R$ 2,00 = R$ 2,02, dos quais R$ 0,02 vieram da nota.

## Esperado

- IRRF do mês R$ 2,02; parte das notas R$ 0,02.

## Variação: a dispensa da parte estimada olha o mês inteiro

| data       | operação | ativo        | valor       | nota aplicada | IRRF impresso na nota |
| ---------- | -------- | ------------ | ----------- | ------------- | --------------------- |
| 10/06/2026 | venda    | ITSA4 (ação) | R$ 550,00   | sim           | R$ 0,02               |
| 11/06/2026 | venda    | PETR4 (ação) | R$ 9.000,00 | não           | —                     |

A soma do mês (0,005% × R$ 9.550,00 = R$ 0,4775) não passa de R$ 1,00: a venda sem nota não tem estimativa. O que a nota mostra como descontado continua valendo: IRRF do mês R$ 0,02.

## Rateio dentro da nota

Nota com três vendas de R$ 550,00, uma compra de R$ 1.000,00 e IRRF de R$ 0,08.

| linha   | parte exata | para baixo | com os centavos que sobram |
| ------- | ----------- | ---------- | -------------------------- |
| venda 1 | R$ 0,02666… | R$ 0,02    | R$ 0,03                    |
| venda 2 | R$ 0,02666… | R$ 0,02    | R$ 0,03                    |
| venda 3 | R$ 0,02666… | R$ 0,02    | R$ 0,02                    |
| compra  | —           | —          | não leva                   |

Os dois centavos vão para as maiores frações e, no empate, na ordem da nota; a soma fecha em R$ 0,08. Linhas que a B3 juntou num lançamento somam as partes.
