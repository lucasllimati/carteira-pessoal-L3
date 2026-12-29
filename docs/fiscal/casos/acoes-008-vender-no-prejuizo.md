# acoes-008: O que uma venda no prejuízo faz no imposto do mês

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), arts. 59 e 64; [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 3º, I
- Vigência aplicável: Desde 2015.
- Teste: `apps/api/tests/application/test_loss_use.py`::test_the_loss_lowers_the_tax_of_the_month

Nenhuma regra nova: "Prejuízo que pode ser usado" faz a simulação do caso acoes-007 para cada posição no negativo, uma de cada vez, com as regras dos casos acoes-001 a acoes-004 e fii-002.

## Entrada

| conta | vendas já feitas em 12/2026               | venda **simulada** em 15/12/2026          |
| ----- | ----------------------------------------- | ----------------------------------------- |
| 1     | PETR4 por R$ 30.000,00, lucro R$ 2.000,00 | ITSA4 por R$ 9.500,00, prejuízo R$ 500,00 |
| 2     | PETR4 por R$ 15.000,00, lucro R$ 1.000,00 | ITSA4 por R$ 9.500,00, prejuízo R$ 500,00 |
| 3     | nenhuma                                   | FII por R$ 800,00, prejuízo R$ 200,00     |

## Cálculo

1. O mês já passou do limite: 15% × R$ 2.000,00 = R$ 300,00 sem a venda; 15% × R$ 1.500,00 = R$ 225,00 com ela.
2. Sem a venda, R$ 15.000,00 ≤ R$ 20.000,00: isento. Com ela, R$ 24.500,00 > R$ 20.000,00: 15% × (R$ 1.000,00 − R$ 500,00) = R$ 75,00.
3. Não há lucro no mês: o prejuízo fica para compensar, só com lucro de FII.

## Esperado

- Conta 1: imposto do mês **cai** R$ 75,00.
- Conta 2: imposto do mês **sobe** R$ 75,00, mesmo vendendo no prejuízo.
- Conta 3: imposto igual e mais R$ 200,00 de prejuízo a compensar em FII.
