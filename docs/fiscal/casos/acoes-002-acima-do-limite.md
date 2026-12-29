# acoes-002: Vendas de ações acima de R$ 20 mil pagam 15% menos o IRRF

- Fonte: código 6015: [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 730; vencimento: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 56, § 5º; [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, II e § 1º, IV; [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), arts. 57 e 63
- Vigência aplicável: Desde 1º/1/2005.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_stock_sales_above_the_limit_pay_15_percent_minus_withholding

## Entrada

| data       | operação | ativo        | valor                       | resultado             |
| ---------- | -------- | ------------ | --------------------------- | --------------------- |
| 10/02/2026 | venda    | ITSA4 (ação) | valor da venda R$ 30.000,00 | resultado R$ 4.000,00 |

## Cálculo

1. R$ 30.000,00 > R$ 20.000,00 → tributável.
2. Imposto: 15% × R$ 4.000,00 = R$ 600,00.
3. IRRF estimado: 0,005% × R$ 30.000,00 = R$ 1,50 (acima de R$ 1,00, retido).
4. DARF: R$ 600,00 − R$ 1,50 = R$ 598,50, código 6015, vence no último dia útil de março (31/03/2026).

## Esperado

- IR devido R$ 600,00 · DARF R$ 598,50 · vencimento 31/03/2026.
