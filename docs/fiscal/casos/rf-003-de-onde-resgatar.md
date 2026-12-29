# rf-003: de onde resgatar primeiro (renda fixa e Tesouro)

- **Fontes e vigência:** as do caso [rf-001](rf-001-liquido-estimado.md) (Lei 11.033/2004, Decreto 6.306/2007 e Lei 15.588/2026). Não há regra nova: este caso só ordena resgates que o rf-001 já calcula.
- **Testes:** `apps/api/tests/application/test_redeem_order.py`, `apps/web/src/app/renda-fixa/redeem-card.test.tsx`.

## Regras

- Entram renda fixa e Tesouro em reais, abertos. O valor de hoje é o preço de resgate do Tesouro, a curva da taxa combinada ou o último saldo informado, nessa ordem.
- **Mordida** = (IOF + IR) ÷ valor bruto, no resgate hoje. A fila vai da menor para a maior; no empate, o de maior valor líquido.
- A **reserva de emergência** fica no fim, seja qual for o imposto.
- **Valor pedido:** é líquido (o que cai na conta). Sai do primeiro da fila inteiro e do último em parte; a parte leva a mesma proporção de cada aplicação, como no rf-001.
- **Quando o imposto cai:** o primeiro dia em que o mesmo valor paga menos: 30 dias (fim do IOF) ou 181, 361 e 721 dias (troca de faixa).
- **Fora da fila, com aviso:** sem tributação informada, sem regra na data, ou tributado sem saldo informado nem curva (o rendimento é desconhecido, e "sem imposto" seria engano).

## Limites

- O app não sabe de carência, liquidez, multa nem do deságio de vender antes do vencimento.
- Pagar menos imposto não quer dizer que é o investimento certo para resgatar: a tela diz isso.
- Valem os limites do rf-001 (rateio pelo custo; o banco costuma resgatar por aplicação).

## Entrada e esperado (sintéticos, resgate em 01/03/2027)

R$ 1.000,00 aplicados e R$ 1.100,00 hoje em cada um.

| Situação              | IR       | Mordida | Ordem                            |
| --------------------- | -------- | ------- | -------------------------------- |
| LCI isenta, 100 dias  | R$ 0,00  | 0%      | 1º                               |
| CDB, 800 dias (15%)   | R$ 15,00 | 1,36%   | 2º                               |
| CDB, 170 dias (22,5%) | R$ 22,50 | 2,05%   | 3º; em 11 dias cai R$ 2,50 (20%) |
| LCI da reserva        | R$ 0,00  | 0%      | 4º (sempre por último)           |

- Pedindo R$ 1.642,50: os R$ 1.100,00 da LCI e metade do CDB de 800 dias (R$ 550,00 brutos, R$ 7,50 de IR, R$ 542,50 líquidos).
- Pedindo R$ 1.500,00 só com a LCI: faltam R$ 400,00.
- CDB com 20 dias, R$ 1.010,00: IOF R$ 3,30 (33%) e IR R$ 1,51; esperando 10 dias, R$ 2,56 a menos.
- Confira com um contador; regras podem mudar.
