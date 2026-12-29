# acoes-007: Simular uma venda que faz o mês passar de R$ 20 mil

- Fonte: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), arts. 2º, II e § 1º, IV, e 3º, I; [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), arts. 57, 59 e 63
- Vigência aplicável: Desde 1º/1/2005.
- Teste: `apps/api/tests/application/test_sale_simulation.py`::test_sale_that_crosses_the_limit_taxes_the_earlier_sales_too

Nenhuma regra nova: a simulação "E se eu vender?" apura o mês sem a venda e com ela, pelas regras dos casos acoes-001 e acoes-002, e mostra a diferença.

## Entrada

| data       | operação           | ativo        | valor                       | resultado             |
| ---------- | ------------------ | ------------ | --------------------------- | --------------------- |
| 02/12/2026 | venda feita        | PETR4 (ação) | valor da venda R$ 15.000,00 | resultado R$ 1.000,00 |
| 15/12/2026 | venda **simulada** | ITSA4 (ação) | valor da venda R$ 10.500,00 | resultado R$ 500,00   |

## Cálculo

1. Sem a venda: R$ 15.000,00 ≤ R$ 20.000,00 → isento, imposto zero.
2. Com a venda: R$ 25.500,00 > R$ 20.000,00 → todo o ganho do mês é tributável, inclusive o da venda já feita.
3. Imposto: 15% × (R$ 1.000,00 + R$ 500,00) = R$ 225,00.
4. IRRF estimado: 0,005% × R$ 25.500,00 = R$ 1,275 → R$ 1,27 (crédito para baixo).
5. DARF do mês: R$ 225,00 − R$ 1,27 = R$ 223,73.

## Esperado

- Imposto a mais no mês R$ 225,00 (não 15% de R$ 500,00) · DARF R$ 223,73 · sobra depois do imposto R$ 10.500,00 − R$ 225,00 = R$ 10.275,00.
