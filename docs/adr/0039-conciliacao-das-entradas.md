# 0039. Conciliação das entradas: renda, reembolso e caixinha

- **Status:** aceito
- **Data:** 2026-12-26

## Contexto

Toda entrada na conta somava como renda. Quem paga 1.500 no mercado e recebe 1.000 de volta via Pix via 1.000 a mais de renda e um gasto que não era só seu; quem guarda 1.500 na caixinha e tira depois via 1.500 a mais dos dois lados. Dar a categoria do gasto à entrada já abatia, mas no mês do reembolso, sem dizer qual gasto ele devolve e sem dividir uma entrada entre dois gastos.

## Decisão

1. **Reembolso é uma ligação com valor** (`finance_reimbursements`: gasto, entrada, quanto). Um gasto aceita vários reembolsos e uma entrada pode devolver vários gastos; nenhum dos lados passa do próprio valor.
2. **O lançamento nunca muda.** Os totais (resumo, orçamento, tendências, calendário, etiquetas, visão da família) somam a parte da pessoa: o valor do banco menos o que está ligado, cada lado no seu mês. Saldo da conta, fatura e projeção em caixa usam o valor inteiro.
3. **Caixinha usa as categorias fora dos totais** que já existiam, com uma regra por texto do extrato. O app sugere; só a pessoa confirma.
4. **Gasto dividido** (`own_share`): a pessoa diz a parte dela na hora da compra, e os totais contam só isso desde já. Conforme os reembolsos são ligados, o que falta receber cai. Se devolverem mais que o combinado, o gasto diminui mais.
5. Entrada sem origem continua somando como renda até a pessoa dizer o que é, com aviso no Resumo: tirar sozinho esconderia renda de verdade.
6. **O par pode ser de qualquer período**, e quem não tem o lançamento o cria na hora. A sugestão é da API (falta receber, costume, valor) e olha só 60 dias, para não chutar; quem confirma é a pessoa.
7. **Troco não é pendência**: sobra de até R$ 5 e 5% da entrada (80,00 por uma conta de 79,90) continua contando como entrada, sem pedir outra resposta.

## Consequências

- O mês da compra muda quando o reembolso chega no mês seguinte: é o certo para o gasto, mas um mês fechado pode mudar.
- Lançamento com reembolso ligado não vira transferência nem muda de valor antes de desfazer a ligação; apagar um dos dois desfaz.
- O rendimento da caixinha vem embutido no resgate e fica fora da renda: o extrato não separa.
