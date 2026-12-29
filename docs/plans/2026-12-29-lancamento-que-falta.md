# O lançamento que falta e a compra dentro da fatura

**Caso.** Alguém devolveu por Pix uma compra feita no cartão. No app só existe o pagamento da
fatura, então a devolução era ligada à fatura inteira, sem data nem detalhe da compra.

**Decisões**

- **Criar já ligado.** Na tela do lançamento, "Lançar a compra que falta" pede o essencial e só
  grava ao salvar, no mesmo pedido: ou entra tudo, ou nada.
- **Separar da fatura.** A compra vira um gasto na data dela. Na mesma conta e no mesmo dia entra
  uma linha do mesmo valor, ligada ao pagamento: o pagamento conta só o resto, e o saldo não muda.
  Sem a compra, o pagamento ou a ligação, a linha some sozinha.
- **O alerta "Fatura contando duas vezes?"** ignora a compra separada. Se depois as compras do
  cartão entrarem e o pagamento virar transferência, a separação é desfeita antes.
- **O resto a receber.** Voltou menos que a compra: o que falta é da pessoa ou fica a receber.
- **O que é este dinheiro?** A janela pergunta isso e mostra só o que serve: gasto, dividido,
  devolução, outra conta minha ou fatura. O que não combina com a resposta sai do formulário.
- **Só mudou de conta.** Liga no outro lado do extrato (até 3 dias) ou o cria, nos dois sentidos. O
  rendimento conta quando cai na corretora, não no saque.
- **Paguei o que eu devia.** Alguém comprou para a pessoa: a dívida é anotada (antes, ou na hora
  de lançar o Pix) e o pagamento a quita. A compra não é lançada: o gasto é o pagamento, com o dia
  dela como referência. Fica fora: dinheiro emprestado, que é contrato em Dívidas.
- **Data de referência.** Só informa; o mês em que conta é o da data do lançamento. Também põe as
  sugestões de ligação perto do dia certo.
- **Menos lista.** Cinco sugestões primeiro, "Ver mais" para o resto.
- **Tabela.** A caixa tem a altura da tela, com títulos e descrição parados.

**Fica de fora.** Compra parcelada por este atalho: use "Novo lançamento", que já cuida das parcelas.
Pôr de volta da Lixeira uma compra separada não refaz a separação, como nas outras ligações.
