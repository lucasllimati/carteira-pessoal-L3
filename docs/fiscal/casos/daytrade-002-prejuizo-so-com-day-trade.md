# daytrade-002: Prejuízo de day trade só abate lucro de day trade

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 65, §§ 10 e 11; [Perguntão 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 709
- Vigência aplicável: desde 1º/1/2005 (regras do app)
- Teste: `apps/api/tests/domain/tax/test_tax_day_trade.py`::test_day_trade_losses_only_offset_day_trade_gains

## Entrada

| data       | operação             | valor        | resultado   |
| ---------- | -------------------- | ------------ | ----------- |
| 07/04/2026 | day trade de ações   | R$ 5.000,00  | -R$ 300,00  |
| 08/04/2026 | venda comum de ações | R$ 30.000,00 | R$ 1.000,00 |
| 06/05/2026 | day trade de ações   | R$ 6.000,00  | R$ 500,00   |

## Cálculo

1. Abril: operações comuns 15% × R$ 1.000,00 = R$ 150,00, menos IRRF de 0,005% × R$ 30.000,00 = R$ 1,50. O prejuízo de day trade (R$ 300,00) não abate.
2. Maio: day trade R$ 500,00 - R$ 300,00 = R$ 200,00 × 20% = R$ 40,00, menos IRRF de 1% × R$ 500,00 = R$ 5,00.

## Esperado

- Abril: DARF R$ 148,50. Maio: DARF R$ 35,00.
