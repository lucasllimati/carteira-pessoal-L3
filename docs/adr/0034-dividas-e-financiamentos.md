# ADR 0034: dívidas e financiamentos calculados pelo contrato

- **Status:** Aceito
- **Data:** 2026-12-25
- **Decisores:** dono do projeto, que aprovou a ideia B2 (dívidas e financiamentos) em 2026-12-25.

## Contexto

Quem tem empréstimo ou financiamento quer saber quanto ainda deve, quanto vai de juros e se vale abater a dívida ou investir. O banco mostra o saldo, mas não a comparação, e não há fonte grátis com esses dados.

## Decisão

- **A pessoa informa o contrato** (valor, taxa, número de parcelas, primeiro vencimento e tabela SAC ou Price), e o app calcula o resto. Nada vai para fora.
- **Parcelas vencidas contam como pagas.** Atraso não é tratado.
- **O saldo do banco vence a conta.** Com um saldo e a data dele, as parcelas seguintes são recalculadas. É assim que entram a TR, uma amortização já feita e as diferenças de arredondamento.
- **Taxa ao ano é a efetiva.** O contrato costuma trazer também a nominal, que é menor.
- **Amortizar ou investir** compara taxas: abater a dívida rende a taxa dela, sem imposto e sem risco. A pessoa digita o rendimento líquido do investimento. O app mostra a conta e não recomenda produto.
- **Não entra no patrimônio.** A casa ou o carro financiado também não está lá; descontar só a dívida mostraria uma pobreza que não existe.
- Tabela `finance_loans` (migração 0076), com o nome cifrado, até 50 por pessoa, na exportação da conta.

## Alternativas

- **Pedir só o saldo e a parcela:** mais rápido de preencher, mas sem os juros já pagos nem a conta de amortizar.
- **Ler a dívida pelos lançamentos:** o extrato traz a parcela, não quanto dela é juro.
- **Corrigir pela TR sozinho:** pediria a série do Banco Central e a regra de cada contrato. O saldo informado resolve com menos erro.

## Consequências

Seguro, tarifa e TR ficam de fora até a pessoa informar o saldo do banco, e a tela avisa.
