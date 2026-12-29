# acoes-001: Vendas de ações no mês até R$ 20 mil têm o lucro isento

- Fonte: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 3º, I; [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 59, I; [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 707
- Vigência aplicável: Desde 1º/1/2005, sem alteração até 20/11/2026.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_stock_sales_up_to_the_limit_are_exempt

## Entrada

| data       | operação | ativo        | valor                       | resultado             |
| ---------- | -------- | ------------ | --------------------------- | --------------------- |
| 12/01/2026 | venda    | ITSA4 (ação) | valor da venda R$ 15.000,00 | resultado R$ 3.000,00 |

## Cálculo

1. Alienações de ações no mês: R$ 15.000,00 ≤ R$ 20.000,00 → mês isento.
2. Ganho líquido das ações no mês (R$ 3.000,00) sai da base: vai para Isentos, código 20.

## Esperado

- IR devido R$ 0,00 · ganho isento R$ 3.000,00 · DARF nenhum.
