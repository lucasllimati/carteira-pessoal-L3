# daytrade-004: Venda em day trade conta no limite de R$ 20 mil das ações

- Fonte: decisão conservadora (dúvida 25); [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 65, § 15; [Perguntão 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 707
- Vigência aplicável: desde 1º/1/2005 (regras do app)
- Teste: `apps/api/tests/domain/tax/test_tax_day_trade.py`::test_day_trade_sales_count_in_the_stock_exemption_limit

## Entrada

| data       | operação             | valor        | resultado   |
| ---------- | -------------------- | ------------ | ----------- |
| 06/07/2026 | venda comum de ações | R$ 15.000,00 | R$ 1.000,00 |
| 07/07/2026 | day trade de ações   | R$ 6.000,00  | R$ 100,00   |

## Cálculo

1. Alienações de ações no mês: R$ 21.000,00, acima do limite: as operações comuns não ficam isentas.
2. Operações comuns 15% × R$ 1.000,00 = R$ 150,00 (IRRF de 0,005% = R$ 0,75, dispensado); day trade 20% × R$ 100,00 = R$ 20,00, menos IRRF de R$ 1,00.

## Esperado

- DARF R$ 169,00.
