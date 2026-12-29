# etf-001: ETF não tem a isenção e não conta no limite das ações

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 59, § 2º; [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 707
- Vigência aplicável: Desde 2015.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_etf_gain_is_taxed_and_does_not_count_for_the_stock_limit

## Entrada

| data       | operação | ativo        | valor        | resultado           |
| ---------- | -------- | ------------ | ------------ | ------------------- |
| 08/07/2026 | venda    | ação         | R$ 10.000,00 | resultado R$ 500,00 |
| 09/07/2026 | venda    | BOVA11 (ETF) | R$ 15.000,00 | resultado R$ 800,00 |

## Cálculo

1. Limite das ações: só os R$ 10.000,00 de ações contam → mês isento para as ações (R$ 500,00 isentos).
2. ETF tributado: 15% × R$ 800,00 = R$ 120,00.

## Esperado

- IR devido R$ 120,00 · ganho isento R$ 500,00.
