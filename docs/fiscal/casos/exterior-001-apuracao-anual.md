# exterior-001: apuração anual do exterior em dólar e em reais

- Fonte: [Lei 14.754/2023](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/Lei/L14754.htm):
  - art. 2º, § 1º: 15% no ajuste anual, sem dedução;
  - art. 3º, §§ 1º e 2º: ganho na venda, dividendos e variação cambial, pelo regime de caixa;
  - art. 4º: imposto pago no exterior, convertido pela cotação de compra e limitado ao que o rendimento acrescenta ao imposto daqui;
  - art. 9º: perdas compensam no ano e nos seguintes, uma única vez;
  - art. 15: cotação de venda do BCB na data do fato gerador.
- Também: [IN RFB 2.180/2024](https://www.normaslegais.com.br/legislacao/instrucao-normativa-rfb-2180-2024.htm), arts. 10 e 57.
- Decisão do dono (2026-12-18, dúvida 1): o custo é convertido pela PTAX de venda do dia da compra e a venda pela PTAX de venda do dia da venda.
- Vigência: desde 01/01/2024 (lei, art. 49). Vendas anteriores só formam o custo médio.
- Testes:
  - `apps/api/tests/domain/tax/test_tax_foreign.py` (todos);
  - `apps/api/tests/api/test_tax_foreign_routes.py::test_the_year_in_dollars_and_in_reais`.

## Entrada (sintética)

| data       | operação  | ativo        | valor                                | PTAX venda | PTAX compra |
| ---------- | --------- | ------------ | ------------------------------------ | ---------- | ----------- |
| 20/03/2025 | compra    | VOO, 2 cotas | US$ 1.000,00                         | 5,00       |             |
| 21/05/2025 | venda     | VOO, 1 cota  | US$ 600,00                           | 6,00       |             |
| 16/06/2025 | dividendo | VOO          | US$ 7,00 recebidos, US$ 3,00 retidos | 6,00       | 5,99        |

## Cálculo

1. **Custo da cota vendida:** US$ 500,00 × 5,00 = R$ 2.500,00 (PTAX do dia da compra).
2. **Venda:** US$ 600,00 × 6,00 = R$ 3.600,00. O resultado é US$ 100,00, ou R$ 1.100,00 (a variação cambial entra no ganho).
3. **Dividendo bruto:** US$ 10,00 × 6,00 = R$ 60,00.
4. **Imposto retido lá fora:** US$ 3,00 × 5,99 = R$ 17,97 (PTAX de compra).
5. **Imposto do ano:**
   - resultado: R$ 1.100,00 + R$ 60,00 = R$ 1.160,00;
   - imposto: 15% = R$ 174,00.
6. **Quanto o imposto de lá abate:**
   - o dividendo acrescenta 15% × R$ 60,00 = R$ 9,00 ao imposto daqui;
   - abate o menor entre R$ 17,97 e R$ 9,00, ou seja, R$ 9,00.

## Esperado

- **A pagar no ajuste anual: R$ 165,00** (R$ 174,00 menos os R$ 9,00 do imposto pago lá fora; decisão do dono, dúvida 28).
- Cada valor aparece em dólar e em reais, com a PTAX e o dia dela.

## Variações cobertas pelos testes do domínio

- **Prejuízo:**
  - é levado para o ano seguinte e usado uma única vez;
  - com resultado negativo, nada é abatido.
- **Dia sem PTAX:**
  - usa a última cotação disponível, até 7 dias antes, e mostra o dia (decisão do dono, dúvida 27);
  - sem cotação nesse intervalo, o ano não é calculado e a tela diz quais dias faltam.
- **Desdobramento e bonificação:** atualizam as duas moedas juntas.
- **Provento sem o bruto informado:**
  - o valor recebido conta como bruto e nada é abatido;
  - a tela avisa que a base pode estar menor (não é o lado seguro).
- **Crédito com perda anterior:**
  - o desconto é só o que o provento ainda acrescenta à base já compensada;
  - exemplo: perda de R$ 500 e dividendo de R$ 600 dão base R$ 100, imposto R$ 15,00 e desconto R$ 15,00.
- **Vários proventos:** o desconto vai pela data do pagamento e nunca passa do imposto do ano.
- **Venda de ação comprada antes de 2024:** custo pela PTAX de cada compra; sem atualização dos bens (decisão do dono, dúvida 29).
- **Bonificação em dólar:** o custo informado é convertido pela PTAX de venda do dia do evento, como uma compra (decisão do app, sem fonte própria).

## Observação

O imposto pago lá fora só pode ser deduzido se houver acordo ou reciprocidade com o país (art. 4º, I e II) e se não puder ser devolvido lá (§ 3º; o app não sabe disso). Para os EUA, o dono decidiu em 18/12/2026 que abate (dúvida 28); a tela manda confirmar com um contador.
