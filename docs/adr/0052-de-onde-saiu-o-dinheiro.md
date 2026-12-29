# 0052. De onde saiu o dinheiro: ordem das rendas, com exceções

- **Status:** aceito
- **Data:** 2026-12-28

## Contexto

O caminho do dinheiro juntava todas as rendas num bolo e o repartia pelos gastos. Quem recebe salário e lucros via os lucros "pagando" quase tudo, embora tivesse vivido do reembolso e do salário e guardado os lucros.

## Decisão

1. **Ordem automática:** os gastos do mês, por data, saem da primeira renda da ordem até ela acabar. Padrão: reembolsos, salário e pró-labore, outras rendas, sem categoria, lucros da empresa e, por último, rendimentos. O reembolso ligado a um gasto já o abate antes disso (ADR 0039).
2. **A ordem é da pessoa** (`finance_categories.pay_order`) e vale para todos os meses.
3. **Exceção gasto a gasto** (`finance_transactions.paid_by_id`): uma renda do mês do gasto ou do anterior. O que ela não cobre segue a ordem. A origem também pode ser um resgate: na mesma conta, a escolha é a ligação da caixinha (ADR 0040); na compra do cartão, `paid_by_id`. Um gasto tem uma origem só, e a escolha nova desfaz a de antes.
4. **O que foi guardado sai da última renda da ordem;** o resto ficou na conta. O que falta vem do que a pessoa já tinha.
5. **Uma conta só** (`domain/finance/funding.py`) alimenta o desenho, a lista e a janela do gasto. As ligações da ordem são derivadas na leitura, nunca gravadas.
6. **As datas dentro do mês não contam:** o salário do dia 30 paga o mercado do dia 5. Exigir a data faria quase tudo sair "do que você já tinha".
7. **Conciliar por renda** (2026-12-28): a mesma exceção, para vários gastos de uma vez, tudo ou nada. "Conferido" é a exceção gravada: não há marca nova no banco. Vale também para o que foi guardado ou investido, que sem escolha segue saindo da última renda.
8. **O resgate paga primeiro** (2026-12-28, a pedido do dono): quem tira da caixinha tira para gastar. O resgate do valor da compra, perto do dia, já aparece ligado a ela sem confirmação (a mesma sugestão do ADR 0040); o que pagou a fatura cobre as compras dela; o resto dos resgates sai antes das rendas.
9. **A compra no cartão sai do dinheiro do mês em que a fatura vence**, não do mês da compra. O gasto do Resumo e do orçamento continua no mês da compra. A tela diz quanto guardar para as próximas faturas, a ideia do YNAB de separar o dinheiro na hora da compra.
10. **A fatura vem do dia do fechamento e a pessoa pode trocar pela vizinha** (`finance_transactions.invoice_month`, migração 0104): a loja às vezes manda a cobrança dias depois. Vale para a fatura, as próximas, as parcelas que faltam e o caminho do dinheiro. Só a anterior ou a seguinte; se a data da compra mudar para longe, a escolha deixa de valer.
11. **Quem recebe a renda é a fatura** (2026-12-29, a pedido do dono): a compra no cartão é uma dívida com o cartão. A janela da compra mostra a fatura; a renda ou o resgate se escolhe uma vez, na fatura inteira (grava `paid_by_id` em cada compra dela). A escolha por compra continua, para a exceção. Compra que chega depois fica no automático até a pessoa escolher de novo, e a tela diz isso.
12. **Rendimentos por último** (2026-12-29, a pedido do dono): quem investe costuma reinvestir o que rende. O rendimento só paga um gasto se faltar todo o resto, e o que foi guardado sai dele primeiro. A escolha mostra os tipos separados: renda principal, lucros, resgates, outras e rendimentos (`income_group`, pelo nome da categoria).
13. **O reembolso ligado aparece no desenho** (2026-12-29, a pedido do dono): a API manda as devoluções à parte (`returned`), e a web as desenha como a origem Reembolsos. A divisão pela ordem continua só com a parte da pessoa; nenhum total muda.

## Alternativas

- **Rateio proporcional entre as rendas:** é o que o desenho antigo sugeria, e não é como a pessoa usa o dinheiro.
- **Mudar a data da compra para ela trocar de fatura:** mudaria o mês do gasto e a duplicidade na importação.
- **Gravar cada ligação automática:** ficaria velha a cada importação.

## Consequências

- Migração 0102 e exportação v79; a fatura escolhida, migração 0104 e v81. Saldo, renda e gasto não mudam.
- Só em reais. Estorno abate a própria categoria no mês, como no Resumo.
- O caminho do dinheiro não soma o mesmo que os gastos do Resumo quando há cartão: um é o que saiu, o outro, o que foi comprado.
- A entrada escolhida para um gasto do mês seguinte aparece como "ficou na conta" no mês dela.
