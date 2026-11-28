# jcp-001: IR retido no JCP, 15% até 2025 e 17,5% desde 2026

- Fonte: [Lei 9.249/1995](https://www.planalto.gov.br/ccivil_03/leis/l9249.htm), art. 9º, § 2º; [Lei Complementar 224/2025](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp224.htm), que alterou o § 2º para 17,5% com efeitos desde 1º/1/2026 (regulamentada pelo Decreto 12.808/2025). A B3 passou a usar 17,5% desde 1º/1/2026 (Ofício Circular 026/2025-VPE).
- Vigência aplicável: 15% de 1º/1/1996 a 31/12/2025; 17,5% desde 1º/1/2026.
- Teste: `apps/api/tests/domain/tax/test_tax_rules.py`::test_jcp_withholding_is_15_until_2025_and_17_5_from_2026 e `apps/api/tests/domain/test_income_auto.py` (estimativa).

## Entrada

| anúncio | data com | aprovação (crédito) | pagamento | valor bruto por ação | posição na data com |
|---|---|---|---|---|---|
| JCP ITSA4 | 13/02/2026 | 20/01/2026 | 02/03/2026 | R$ 0,0242425 | 1.000 |
| JCP ITSA4 | 13/02/2026 | 15/12/2025 | 02/03/2026 | R$ 0,10 | 1.000 |

## Cálculo

1. Bruto = quantidade na data com × valor por ação, arredondado a centavos (HALF_EVEN).
2. IRRF = bruto × alíquota vigente na **data do crédito** (aprovação; sem ela, a do pagamento), arredondado a centavos.
3. Líquido = bruto − IRRF.

## Esperado

- 1º anúncio (crédito em 2026): bruto R$ 24,24; IRRF 17,5% = R$ 4,24; líquido R$ 20,00.
- 2º anúncio (crédito em 2025, pago em 2026): bruto R$ 100,00; IRRF 15% = R$ 15,00; líquido R$ 85,00.
- É uma **estimativa**: a corretora e o Excel de Movimentação da B3 trazem o valor exato (que substitui o estimado). Ver a dúvida 20 sobre a data que define a alíquota.
