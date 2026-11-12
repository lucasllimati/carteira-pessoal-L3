# DARF mensal e IRPF anual

Status: `confirmar` em todas as linhas.

## DARF (renda variável BR)
- Código de receita 6015 (pessoa física, ganhos líquidos em bolsa). Status: confirmar.
- Vencimento: último dia útil do mês seguinte ao da apuração. Status: confirmar.
- Valor mínimo R$ 10,00; abaixo disso, acumula para o mês seguinte. Status: confirmar.
- Atraso: multa de mora 0,33%/dia (limite 20%) + juros Selic. Status: confirmar.
- O sistema calcula e gera o demonstrativo; **não emite** a guia (emissão no Sicalc/Receita).

## IRPF: Bens e Direitos (posição em 31/12, a custo de aquisição)
Mapeamento de referência (validar no programa do ano):
| Ativo | Grupo | Código |
|---|---|---|
| Ações (BR) | 03 | 01 |
| Ações/stocks no exterior | 03 | 01 (com país) |
| Tesouro Direto, títulos públicos | 04 | 02 |
| BDR, ativos negociados em bolsa no Brasil não classificados | 04 | 04 |
| Fundos de investimento | 07 | 01 |
| Fiagro | 07 | 02 |
| FII | 07 | 03 |
| ETF de renda variável (BR) | 07 | 08 |
| Outros fundos/ETFs no exterior | 07 | 99 |

- Descrição gerada: quantidade, ativo, CNPJ/ticker, corretora, custo médio. Ex.: "Em 31/12/AAAA, possuía N cotas de XXXX11 (CNPJ ...), adquiridas a custo médio de R$ ...".
- Situação em 31/12 do ano anterior e do ano-base, sempre a custo, nunca a valor de mercado.

## IRPF: rendimentos
- Isentos: dividendos, rendimentos de FII, lucro em vendas ≤ R$ 20 mil/mês de ações.
- Exclusivos: JCP, renda fixa.
- Renda variável: demonstrativo mensal (ganhos, prejuízos, IR pago).
- Exterior: ficha de aplicações financeiras no exterior (Lei 14.754/2023).
- Despesas dedutíveis (saúde, educação, previdência) vindas da central financeira (fase F3).
