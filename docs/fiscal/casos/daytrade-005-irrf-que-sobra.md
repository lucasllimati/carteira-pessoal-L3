# daytrade-005: O IRRF de day trade que sobra abate os meses seguintes do ano

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 65, §§ 8º e 9º; [Perguntão 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), perguntas 714 e 715
- Vigência aplicável: desde 1º/1/2005 (regras do app)
- Teste: `apps/api/tests/domain/tax/test_tax_day_trade.py`::test_day_trade_withholding_left_offsets_the_next_months_of_the_year

## Entrada

| data       | operação             | valor        | resultado   |
| ---------- | -------------------- | ------------ | ----------- |
| 05/01/2026 | day trade de ações   | R$ 2.000,00  | R$ 100,00   |
| 06/01/2026 | day trade de ações   | R$ 2.000,00  | -R$ 200,00  |
| 10/02/2026 | venda comum de ações | R$ 30.000,00 | R$ 1.000,00 |

## Cálculo

1. Janeiro: IRRF de 1% × R$ 100,00 = R$ 1,00 no dia 5; o mês fecha com prejuízo de day trade e não tem imposto: o R$ 1,00 sobra.
2. Fevereiro: 15% × R$ 1.000,00 = R$ 150,00, menos o IRRF do mês (R$ 1,50) e o de janeiro (R$ 1,00). O saldo não passa para o ano seguinte.

## Esperado

- Fevereiro: DARF R$ 147,50.
