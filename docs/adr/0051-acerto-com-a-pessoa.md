# 0051. Acerto com a pessoa: um Pix paga vários gastos

- **Status:** aceito
- **Data:** 2026-12-28

## Contexto

Quem paga pelos outros recebe um Pix só por várias coisas: um Pix que fez, compras no cartão, um empréstimo. O app ligava uma por uma, abrindo cada gasto. Em compra parcelada, às vezes a pessoa paga a parcela do mês e às vezes a compra toda, antes de as parcelas chegarem na fatura.

## Decisão

1. **Uma tela de acerto**, aberta pelo Pix ou por A receber: marcar o que ele paga, de qualquer mês, conta ou cartão, e ligar tudo num pedido só. Tudo ou nada.
2. **Dizer de quem é em lote:** vários gastos marcados em Lançamentos passam a ser de uma pessoa, com o lembrete.
3. **O que não é devolução de um gasto já lançado vira crédito** (`finance_income_credits`), descontado da entrada no mesmo lugar em que se descontam os reembolsos (`_linked`): todos os totais acompanham.
4. **Parcela ou compra toda, em cada compra.** O adiantado fica preso à compra (`purchase_id`) e quita cada parcela na importação: mesma conta, mesmo texto, mesmo total de parcelas e número maior. Uma por número: outra compra igual continua a receber.
5. **A sobra é uma pergunta:** crédito da pessoa ou renda. O app não escolhe.
6. **Empréstimo avulso no mesmo Pix:** a parte que o pagou só deixa de ser renda (`is_spent`); desfazer o recebido devolve.

## Alternativas

- **Escolher vários na janela do lançamento:** a soma contra o valor do Pix só apareceria no fim, e o crédito não teria lugar.
- **Criar as parcelas futuras na hora:** duplicariam quando a fatura chegasse.

## Consequências

- Migração 0101 e exportação v78. Quem adiantou é cifrado e entra na troca da chave.
- Fica de fora do acerto: outra moeda e o que se repete todo mês (este se marca em "Já recebi").
- Parcela digitada à mão, sem importar, é quitada na próxima importação ou no próximo acerto.
