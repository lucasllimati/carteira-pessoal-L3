# acoes-005: Vendas de ações que somam exatamente R$ 20 mil no mês são isentas; um centavo acima, não

- Fonte: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 3º, I ("igual ou inferior a R$ 20.000,00"); [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 59, I; [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 707
- Vigência aplicável: Desde 1º/1/2005, sem alteração até 20/11/2026.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_stock_sales_of_exactly_the_limit_are_exempt_and_one_cent_more_is_not

## Entrada

| data       | operação | ativo | valor        | resultado   |
| ---------- | -------- | ----- | ------------ | ----------- |
| 09/03/2026 | venda    | ação  | R$ 12.000,00 | R$ 2.000,00 |
| 23/03/2026 | venda    | ação  | R$ 8.000,00  | R$ 1.000,00 |
| 08/04/2026 | venda    | ação  | R$ 12.000,00 | R$ 2.000,00 |
| 22/04/2026 | venda    | ação  | R$ 8.000,01  | R$ 1.000,00 |

## Cálculo

1. Março: alienações somam R$ 20.000,00, igual ao limite → mês isento; ganho de R$ 3.000,00 isento.
2. Abril: R$ 20.000,01 > R$ 20.000,00 → o ganho do mês todo é tributável: 15% × R$ 3.000,00 = R$ 450,00.
3. IRRF de abril: 0,005% × R$ 20.000,01 = R$ 1,0000005 (acima de R$ 1,00, retido), para baixo: R$ 1,00 (caso darf-003).

## Esperado

- Março: IR devido R$ 0,00 · ganho isento R$ 3.000,00.
- Abril: IR devido R$ 450,00 · DARF R$ 449,00 · vencimento 29/05/2026.
