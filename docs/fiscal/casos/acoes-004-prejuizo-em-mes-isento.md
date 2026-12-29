# acoes-004: Prejuízo de ações em mês isento continua compensável

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 59, § 1º; [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 729 (Atenção)
- Vigência aplicável: Desde 2015.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_stock_loss_in_an_exempt_month_is_still_carried

## Entrada

| data       | operação | ativo | valor        | resultado              |
| ---------- | -------- | ----- | ------------ | ---------------------- |
| 06/05/2026 | venda    | ação  | R$ 10.000,00 | resultado −R$ 1.000,00 |
| 03/06/2026 | venda    | ação  | R$ 30.000,00 | resultado R$ 2.000,00  |

## Cálculo

1. Maio: vendas até o limite, mas o resultado é negativo: R$ 1.000,00 de prejuízo a compensar (informar no Demonstrativo da Renda Variável).
2. Junho: R$ 2.000,00 − R$ 1.000,00 = base R$ 1.000,00 → imposto R$ 150,00.

## Esperado

- Junho: IR devido R$ 150,00.
