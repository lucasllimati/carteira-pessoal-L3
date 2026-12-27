# 0041. Conferir o saldo com o banco e fechar o mês

- **Status:** aceito
- **Data:** 2026-12-26

## Contexto

O saldo do app é o inicial mais os lançamentos. Quando ele não batia com o banco, a pessoa só via a diferença (e só com OFX), sem saber a causa, e achava que conciliar resolveria. Editar o saldo inicial até bater escondia o lançamento que faltava, e o erro voltava no mês seguinte.

## Decisão

1. **A pessoa diz quanto o banco mostra** no último dia do mês (hoje, no mês em curso). Guardamos esse valor (`finance_balance_checks`), um por conta e mês. **Se bate é sempre derivado**: mudar um lançamento antigo faz a conferência falhar à vista.
2. **O app aponta causas, não corrige.** Lançado duas vezes (até 3 dias; duas linhas iguais do extrato só se explicam a diferença), tipo trocado, lançado à mão que o banco não tem, transferência só do outro lado, mais de 10 dias vazios e saldo inicial nunca conferido. A que sozinha zera a diferença vem primeiro. A busca começa depois da última conferência que ainda bate.
3. **Ajuste é o último recurso:** um lançamento comum, visível e que se exclui, na categoria "Ajuste de saldo", sempre fora dos totais. Ela não muda de nome, não volta a contar e não é apagada. Também não entra em Guardado e investido.
4. **Fechar o mês** (`finance_closed_months`) exige o mês terminado e toda conta batendo. Pendência de categoria não impede: não mexe no saldo.
5. **Fechado, o saldo fica protegido, não os rótulos.** Lançamento à mão não entra, não sai e não muda de valor, data ou conta; categoria, nome, etiqueta e ligações seguem livres. Reabrir é um clique.
6. **O extrato ainda pode ser importado** num mês fechado: recusar esconderia movimento de verdade. Se o saldo mudar, a tela avisa e pede para reabrir.
7. Cartão fica de fora: ele se confere pela fatura.

## Consequências

- Migração 0089 e exportação v67.
- Um mês fechado pode deixar de bater por extrato importado, importação desfeita ou saldo inicial editado. É avisado, não bloqueado.
- Recorrente de um mês fechado só é lançado depois de reabrir.
