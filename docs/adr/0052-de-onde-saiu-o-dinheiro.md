# 0052. De onde saiu o dinheiro: ordem das rendas, com exceções

- **Status:** aceito
- **Data:** 2026-12-28

## Contexto

O caminho do dinheiro juntava todas as rendas num bolo e o repartia pelos gastos. Quem recebe salário e lucros via os lucros "pagando" quase tudo, embora tivesse vivido do reembolso e do salário e guardado os lucros.

## Decisão

1. **Ordem automática:** os gastos do mês, por data, saem da primeira renda da ordem até ela acabar. Padrão: reembolsos, salário e pró-labore, outras rendas, sem categoria e, por último, lucros da empresa. O reembolso ligado a um gasto já o abate antes disso (ADR 0039).
2. **A ordem é da pessoa** (`finance_categories.pay_order`) e vale para todos os meses.
3. **Exceção gasto a gasto** (`finance_transactions.paid_by_id`): uma renda do mês do gasto ou do anterior. O que ela não cobre segue a ordem. A compra já ligada a um resgate da caixinha (ADR 0040) continua paga por ele.
4. **O que foi guardado sai da última renda da ordem;** o resto ficou na conta. O que falta vem da caixinha retirada e, por fim, do que a pessoa já tinha.
5. **Uma conta só** (`domain/finance/funding.py`) alimenta o desenho, a lista e a janela do gasto. As ligações da ordem são derivadas na leitura, nunca gravadas.
6. **As datas dentro do mês não contam:** o salário do dia 30 paga o mercado do dia 5. Exigir a data faria quase tudo sair "do que você já tinha".

## Alternativas

- **Rateio proporcional entre as rendas:** é o que o desenho antigo sugeria, e não é como a pessoa usa o dinheiro.
- **Gravar cada ligação automática:** ficaria velha a cada importação.

## Consequências

- Migração 0102 e exportação v79. Saldo, renda e gasto não mudam.
- Só em reais. Estorno abate a própria categoria no mês, como no Resumo.
- A entrada escolhida para um gasto do mês seguinte aparece como "ficou na conta" no mês dela.
