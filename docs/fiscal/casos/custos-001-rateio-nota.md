# custos-001: rateio dos custos da nota de corretagem pelo valor de cada operação

- Fonte: [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 708 ("as despesas efetivamente pagas destacadas na nota de corretagem [...] (corretagens, emolumentos etc.) podem ser consideradas na apuração do ganho líquido, sendo acrescidas ao preço de compra e deduzidas do preço de venda"); Lei 8.383/1991, art. 27; RIR/2018, art. 841, § 2º; [IN RFB 1.585/2015](http://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 56, §§ 3º e 4º (os custos entram no custo de aquisição e saem do valor de venda; com várias operações, rateio por valor).
- Vigência aplicável: IN em vigor desde 31/8/2015.
- Teste: `apps/api/tests/domain/test_brokerage.py`::test_costs_are_split_by_value_and_add_up_to_the_cent e ::test_a_bigger_trade_takes_a_bigger_share.

## Entrada

| nota | operações (valor)                | custos  |
| ---- | -------------------------------- | ------- |
| A    | 1.000,00; 1.000,00; 1.000,00     | R$ 1,00 |
| B    | 3.000,00; 1.000,00               | R$ 4,00 |
| C    | compra 1.000,00 e venda 3.000,00 | R$ 4,00 |

## Cálculo

Parte de cada operação = custos × valor da operação ÷ soma dos valores, truncada a centavos; os centavos que sobram vão para as maiores frações, na ordem da nota (escolha do app: nenhuma fonte define o arredondamento, dúvida 16). O IRRF da nota não entra nos custos.

## Esperado

- A: R$ 0,34; R$ 0,33; R$ 0,33.
- B: R$ 3,00; R$ 1,00.
- C: R$ 1,00 na compra (soma ao custo) e R$ 3,00 na venda (abate do valor).

Entram no custo todas as despesas destacadas na nota; taxa lançada como crédito abate (o que conta é o efetivamente pago). O IRRF não é despesa.
