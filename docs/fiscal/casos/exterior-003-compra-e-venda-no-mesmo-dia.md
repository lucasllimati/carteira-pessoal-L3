# exterior-003: compra e venda do mesmo ativo no mesmo dia, no exterior

- Fonte: [Lei 14.754/2023](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/Lei/L14754.htm), arts. 2º, 3º, 9º e 15 (15% no ajuste anual sobre o ganho, sem separar day trade), e [IN RFB 2.180/2024](https://www.normaslegais.com.br/legislacao/instrucao-normativa-rfb-2180-2024.htm), arts. 9º e 10.
- **Sem fonte para a ordem dentro do dia:** nos trechos lidos em 24/12/2026 (lei, arts. 1º a 4º, 9º e 15; IN, até o art. 36) não há regra sobre qual cota sai primeiro numa venda parcial nem sobre operações no mesmo dia. A [Lei 7.713/1988](https://www2.camara.leg.br/legin/fed/lei/1988/lei-7713-22-dezembro-1988-372153-publicacaooriginal-1-pl.html), art. 16, § 2º, manda usar a média ponderada dos custos por espécie, mas também não diz a ordem dentro do dia. O que segue é **decisão do app** (dúvida 33, para o dono confirmar).
- Vigência: vendas desde 01/01/2024 (lei, art. 49). A ordem do dia vale em qualquer data: ela define o custo que chega a essas vendas.
- Testes:
  - `apps/api/tests/domain/tax/test_tax_foreign.py::test_buying_and_selling_on_the_same_day_sells_what_was_held_first`;
  - `apps/api/tests/domain/test_position.py` (posição e preço médio, em qualquer ordem de importação).

## Decisão do app

1. A venda sai primeiro do que a pessoa já tinha antes do dia, pelo preço médio.
2. O que passar disso sai das compras do próprio dia, pelo custo médio delas.
3. O que sobrar das compras do dia entra na posição.

Assim o resultado do dia e a posição que sobra não dependem da ordem em que os arquivos entram (com duas vendas no dia, a ordem só decide qual delas leva cada parte do custo). O imposto é o de sempre: 15% no ajuste anual. Quando há um dia assim, a aba Exterior diz como a conta foi feita e pede para confirmar com um contador.

## Entrada (sintética)

| data       | operação | ativo        | valor                        | PTAX venda |
| ---------- | -------- | ------------ | ---------------------------- | ---------- |
| 04/03/2024 | compra   | VOO, 1 cota  | US$ 100,00                   | 5,00       |
| 02/06/2025 | compra   | VOO, 4 cotas | US$ 600,00 (US$ 150,00 cada) | 6,00       |
| 02/06/2025 | venda    | VOO, 3 cotas | US$ 480,00 (US$ 160,00 cada) | 6,00       |

## Cálculo

1. **Custo da venda em dólar:** 1 cota de antes (US$ 100,00) + 2 do dia (2 × US$ 150,00) = US$ 400,00. Resultado: US$ 80,00.
2. **Custo em reais:** US$ 100,00 × 5,00 + US$ 300,00 × 6,00 = R$ 2.300,00 (cada compra pela PTAX de venda do dia dela).
3. **Venda em reais:** US$ 480,00 × 6,00 = R$ 2.880,00. Resultado: R$ 580,00.
4. **Imposto:** 15% × R$ 580,00 = R$ 87,00.

## Esperado

- **R$ 87,00** no ajuste anual de 2025.
- Em 31/12/2025 sobram 2 cotas, com custo de US$ 300,00 e R$ 1.800,00.

## Se a ordem fosse outra

O imposto muda de lugar no tempo: o custo que não sai nesta venda sai na próxima. No exemplo, pelo preço médio de tudo (US$ 700,00 e R$ 4.100,00 por 5 cotas), o custo da venda seria US$ 420,00 e R$ 2.460,00, o resultado, R$ 420,00, e o imposto de 2025, **R$ 63,00** no lugar de R$ 87,00.
