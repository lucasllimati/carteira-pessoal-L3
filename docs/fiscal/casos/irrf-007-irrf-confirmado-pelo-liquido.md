# irrf-007: O IRRF impresso só vale se a nota confirmar

- Fonte: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, §§ 1º, 4º, 5º e 7º: compensa-se o imposto **retido**, e a retenção de até R$ 1,00 no mês é dispensada. Uma nota pode imprimir o valor sem descontá-lo do dinheiro.
- Vigência aplicável: leitura do app (a lei não fala da nota; dúvida 24). O "Líquido para" da nota é a prova de que o valor saiu.
- Teste: `apps/api/tests/adapters/connectors/test_sinacor.py`::test_the_withheld_tax_counts_only_when_the_net_amount_shows_it e ::test_a_note_without_the_withholding_line_says_nothing_about_it e ::test_a_withholding_bigger_than_the_law_takes_is_not_trusted; `apps/api/tests/domain/tax/test_tax_monthly.py`::test_a_note_without_withholding_is_not_estimated_again; `apps/api/tests/api/test_brokerage_notes_routes.py`::test_changing_the_sale_itself_drops_the_withholding_of_the_note

## Entrada

Nota de venda de R$ 550,00 com R$ 0,18 de taxas.

| "I.R.R.F. s/ operações" | "Líquido para"                   | o IRRF saiu do dinheiro?                 | o que o IR usa              |
| ----------------------- | -------------------------------- | ---------------------------------------- | --------------------------- |
| R$ 0,02                 | R$ 549,80 (550,00 − 0,18 − 0,02) | sim                                      | R$ 0,02 da nota             |
| R$ 0,02                 | R$ 549,82 (550,00 − 0,18)        | não                                      | a estimativa, como sem nota |
| R$ 0,00                 | R$ 549,82                        | a nota diz que nada foi retido           | zero                        |
| sem a linha             | R$ 549,82                        | a nota não diz                           | a estimativa, como sem nota |
| R$ 0,05                 | R$ 549,77                        | saiu, mas passa do que a lei manda reter | a estimativa, como sem nota |

## Cálculo

1. O leitor compara o "Líquido para" com as duas contas, com e sem o IRRF; vale a que fecha melhor.
2. Confirmado, o valor é repartido entre as vendas da nota e substitui a estimativa delas, mesmo que seja zero.
3. Não confirmado, nenhuma venda leva valor: a apuração faz o mesmo que sem nota.
4. Teto: 0,005% × R$ 550,00 = R$ 0,0275, para cima R$ 0,03, mais um centavo de folga para o arredondamento da corretora: até R$ 0,04. Acima disso é leitura errada ou arquivo adulterado. Acima do teto, o app volta à estimativa, que é o que a lei manda reter.
5. Editar a data, o ativo, o lado, a quantidade, o preço ou a moeda da venda tira o valor da nota (volta a estimar); mudar só a taxa o mantém.

## Esperado

- Nota que imprime zero numa venda de R$ 40.000,00: IRRF do mês zero, e o DARF é o imposto inteiro.
- A prévia da nota diz qual dos dois casos é o dela.
