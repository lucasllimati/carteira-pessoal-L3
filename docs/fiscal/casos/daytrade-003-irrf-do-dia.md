# daytrade-003: O IRRF de 1% olha o resultado de cada dia, com as perdas do dia

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 65, §§ 1º, II e 4º; [Perguntão 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), perguntas 705 e 712
- Vigência aplicável: desde 1º/1/2005 (regras do app). Supõe uma corretora só (dúvida 15)
- Teste: `apps/api/tests/domain/tax/test_tax_day_trade.py`::test_day_trade_withholding_nets_the_losses_of_the_same_day

## Entrada

| data       | ativo | resultado do day trade |
| ---------- | ----- | ---------------------- |
| 02/06/2026 | ITSA4 | R$ 200,00              |
| 02/06/2026 | PETR4 | -R$ 50,00              |
| 03/06/2026 | ITSA4 | -R$ 100,00             |

## Cálculo

1. IRRF: 1% × (R$ 200,00 - R$ 50,00) = R$ 1,50 no dia 2; o dia 3 não retém. Não há dispensa de R$ 1,00 no day trade.
2. Imposto do mês: 20% × R$ 50,00 = R$ 10,00; menos R$ 1,50 = R$ 8,50.

## Esperado

- DARF abaixo do mínimo (R$ 10,00): R$ 8,50 somam no próximo mês com imposto.
