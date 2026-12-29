# jcp-001: IR retido no JCP, 15% até 2025 e 17,5% desde 2026 (estimativa conservadora na virada)

- Fonte: [Lei 9.249/1995](https://www.planalto.gov.br/ccivil_03/leis/l9249.htm), art. 9º, § 2º; [Lei Complementar 224/2025](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp224.htm), que alterou o § 2º para 17,5% com efeitos desde 1º/1/2026 (regulamentada pelo Decreto 12.808/2025; link oficial a conferir, o Planalto não respondeu na revisão de 28/11/2026). A B3 passou a usar 17,5% desde 1º/1/2026 (Ofício Circular 026/2025-VPE).
- Vigência aplicável: 15% de 1º/1/1996 a 31/12/2025; 17,5% desde 1º/1/2026. Na virada, a estimativa usa a maior alíquota entre a da aprovação e a do pagamento (dúvida 20, decidida pelo dono em 28/11/2026).
- Teste: `apps/api/tests/domain/tax/test_tax_rules.py`::test_jcp_withholding_is_15_until_2025_and_17_5_from_2026 e `apps/api/tests/domain/test_income_auto.py` (estimativa: `test_jcp_credited_in_2026_withholds_17_5_percent`, `test_jcp_approved_in_2025_and_paid_in_2026_withholds_17_5_percent`, `test_jcp_withholding_is_on_the_rounded_gross`, `test_jcp_approved_and_paid_in_2025_withholds_15_percent` e `test_jcp_without_approval_date_uses_the_payment_date`).

## Entrada

| anúncio   | data com   | aprovação  | pagamento  | valor bruto por ação | posição na data com |
| --------- | ---------- | ---------- | ---------- | -------------------- | ------------------- |
| JCP ITSA4 | 13/02/2026 | 20/01/2026 | 02/03/2026 | R$ 0,0242425         | 1.000               |
| JCP ITSA4 | 13/02/2026 | 15/12/2025 | 02/03/2026 | R$ 0,10              | 1.000               |
| JCP ITSA4 | 13/02/2026 | 20/01/2026 | 02/03/2026 | R$ 0,0286028         | 1.000               |
| JCP ITSA4 | 20/06/2025 | 10/06/2025 | 15/07/2025 | R$ 0,10              | 1.000               |

## Cálculo

1. Bruto = quantidade na data com × valor por ação, arredondado a centavos (HALF_EVEN).
2. IRRF = bruto **já arredondado** (o crédito sai em centavos) × a **maior** alíquota entre a vigente na aprovação e a vigente no pagamento (sem aprovação, a do pagamento), arredondado a centavos (HALF_EVEN). O JCP é tributado no pagamento ou crédito (Perguntão 2026, pergunta 320) e a aprovação do anúncio nem sempre é o crédito: na dúvida, a estimativa fica do lado seguro (líquido menor).
3. Líquido = bruto − IRRF.

## Esperado

- 1º anúncio (crédito em 2026): bruto R$ 24,24; IRRF 17,5% = R$ 4,24; líquido R$ 20,00.
- 2º anúncio (aprovado em 2025, pago em 2026): bruto R$ 100,00; IRRF **17,5%** = R$ 17,50; líquido R$ 82,50. Se o informe mostrar crédito em 2025 com 15%, o Excel de Movimentação traz o valor real e substitui o estimado.
- 3º anúncio (base do IRRF): bruto 1.000 × 0,0286028 = R$ 28,6028 → R$ 28,60; IRRF 17,5% de R$ 28,60 = R$ 5,005 → **R$ 5,00** (HALF_EVEN); líquido R$ 23,60. Sobre o bruto sem arredondar daria R$ 5,01.
- 4º anúncio (aprovado e pago em 2025): IRRF 15% = R$ 15,00; líquido R$ 85,00.
- Sem data de aprovação: vale a do pagamento (02/03/2026, 17,5%); R$ 0,10 × 1.000 = R$ 100,00, IRRF R$ 17,50, líquido R$ 82,50.
- É uma **estimativa**: a corretora e o Excel de Movimentação da B3 trazem o valor exato (que substitui o estimado). No IRPF, o estimado fica fora das linhas (caso irpf-005).
