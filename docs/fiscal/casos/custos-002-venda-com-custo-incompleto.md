# custos-002: venda com parte do custo faltando

- Fonte: [Lei 7.713/1988](https://www2.camara.leg.br/legin/fed/lei/1988/lei-7713-22-dezembro-1988-372153-publicacaooriginal-1-pl.html), art. 16, § 2º ("O custo de aquisição de títulos e valores mobiliários, de quotas de capital e dos bens fungíveis será a média ponderada dos custos unitários, por espécie, desses bens") e § 4º (custo "igual a zero" do bem "cujo valor não possa ser determinado nos termos previsto neste artigo"). Texto lido em 24/12/2026; o Planalto não marca revogação do artigo.
- Alíquotas, isenção e compensação: as dos casos fii-001, fii-002, acoes-001, daytrade-001 e exterior-001.
- Testes:
  - `apps/api/tests/application/test_tax_cost_gaps.py` (os números abaixo);
  - `apps/api/tests/domain/tax/test_tax_monthly.py` (a dúvida que passa de um mês para outro);
  - `apps/api/tests/api/test_tax_cost_gaps_routes.py` (as três abas do imposto).

## Quando acontece

1. A pessoa lançou uma venda maior do que havia em carteira, para corrigir depois (falta uma compra).
2. Há bonificação, subscrição ou direito sem o custo informado.

## O que o app faz

- A parte que falta conta como **custo zero**; o app nunca estima um custo. Quem tem como provar a compra deve lançá-la: aí o custo é o dela, pela média ponderada.
- As vendas saem numa lista (`cost_gaps`), e os meses em que o imposto pode mudar ficam marcados (`uncertain`): o da venda, os das vendas **anteriores do mesmo ativo** (a compra que falta pode ser de antes delas, e aí o preço médio muda) e os seguintes que usam o prejuízo do mesmo grupo ou o DARF abaixo do mínimo que veio deles. Ações, ETF e BDR deixam em dúvida também o day trade, porque a compra que falta pode ser do mesmo dia; o FII só o FII.
- Só leva a marca o que pode mudar: o prejuízo a compensar, por grupo (`doubtful_losses`); o lucro isento, só com venda de ação; e a posição em 31/12, só quando falta uma compra e a venda é do ano ou depois dele.
- **Sem marca, por decisão:** o DARF que, corrigido, cairia abaixo do mínimo de R$ 10,00 e somaria no mês seguinte. A diferença é de no máximo R$ 9,99, e marcar também o mês seguinte de todo DARF em dúvida faria a pessoa desconfiar de números certos.
- A tela avisa **antes de a pessoa copiar, pagar ou declarar**: nas três abas do imposto, na Visão geral, na Agenda, no Fechamento, no relatório anual, no pacote do contador e na simulação de venda.
- Na declaração, a venda de um ano seguinte também conta: a compra que falta pode ser de antes de 31/12, e a posição do ano está menor.

## Exemplos (sintéticos)

| caso                 | lançado                                                                                       | com a venda aceita                                        | com a compra que faltava                                       |
| -------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------- | -------------------------------------------------------------- |
| FII                  | 10 cotas a R$ 90,00; venda de 15 a R$ 100,00                                                  | lucro R$ 600,00, DARF **R$ 120,00**                       | mais 5 a R$ 90,00: lucro R$ 150,00, DARF **R$ 30,00**          |
| Mês seguinte         | a mesma compra; venda de 15 a R$ 85,00 em março e lucro de R$ 1.000,00 com outro FII em abril | março com lucro de R$ 375,00; DARF de abril **R$ 200,00** | março com prejuízo de R$ 75,00; DARF de abril **R$ 185,00**    |
| Venda parcial antes  | 10 cotas a R$ 100,00; venda de 5 a R$ 120,00 em março e venda de 10 em abril                  | DARF de março **R$ 20,00**                                | mais 5 a R$ 40,00 em fevereiro: DARF de março **R$ 40,00**     |
| Lucro isento         | 10 ações a R$ 10,00; venda de 15 a R$ 20,00 com R$ 1,00 de custos                             | isento R$ 199,00                                          | mais 5 a R$ 12,00: isento R$ 139,00                            |
| Day trade            | compra de 1.000 a R$ 10,00 e venda de 1.500 a R$ 11,00 no mesmo dia                           | DARF **R$ 190,00** (a sobra de 500 sai isenta)            | mais 500 a R$ 10,00 no dia: DARF **R$ 285,00**                 |
| Exterior (PTAX 5,00) | 2 cotas a US$ 100,00; venda de 3 a US$ 120,00                                                 | resultado R$ 800,00, imposto **R$ 120,00**                | mais 1 a US$ 110,00: resultado R$ 250,00, imposto **R$ 37,50** |

Quase sempre o imposto sai **maior** do que o real. Sai **menor** em dois casos: a compra que falta é do mesmo dia (day trade), ou veio antes de uma venda parcial e foi mais barata do que o preço médio. Por isso o aviso diz "em geral", e não que pagar assim é seguro.
