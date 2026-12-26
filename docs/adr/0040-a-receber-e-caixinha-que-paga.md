# 0040. A receber com lembrete, compras pagas com a caixinha e nome próprio

- **Status:** aceito
- **Data:** 2026-12-26

## Contexto

O gasto dividido ([ADR 0039](0039-conciliacao-das-entradas.md)) já dizia quanto falta voltar, mas não quem deve nem quando cobrar, e dinheiro emprestado fora da conta não tinha lugar. Quem paga compras com o que estava na caixinha não via essa relação. E o texto do banco ("Amazon") não diz o que foi comprado.

## Decisão

1. **A receber tem duas origens.** Do gasto dividido, o valor é sempre o que falta (derivado; ligar a entrada quita sozinho) e o lembrete só guarda quem e quando. O avulso guarda o valor digitado e a pessoa diz quando recebeu; o de todo mês passa para o mês seguinte. Nada disso muda saldo, renda ou gasto.
2. **O app não fala com ninguém.** Ele lembra a pessoa (Finanças, Visão geral, Agenda e celular) e oferece uma mensagem para ela copiar ou compartilhar. O aviso do celular e o arquivo de calendário não dizem quem deve.
3. **Caixinha → compras é só uma ligação** (`finance_box_uses`). O gasto continua gasto e o resgate continua fora da renda; a ligação diz de onde veio o dinheiro. Descontar a compra faria o gasto sumir. Uma compra é de um resgate só; um resgate paga várias, ou a fatura.
4. **A sugestão é pelo valor**, na mesma conta, de 2 dias antes a 4 depois: primeiro a soma exata de até 4 compras, com menos compras; depois a parecida (uma: até R$ 20 e 10%; várias: até R$ 5 e 2%). As exatas escolhem antes. Só a pessoa confirma.
5. **Categoria sugerida:** o que a pessoa já escolheu para o mesmo texto; senão, uma palavra conhecida no nome de quem recebeu (nunca no nome do banco). Tudo local, sem serviço de fora. Aceitar cria só categorias da lista padrão.
6. **O nome próprio (`title`) fica ao lado da descrição, que não muda:** ela evita duplicar na importação, casa com regras e reembolsos e soma por loja.
7. **Guardado e investido** mostra as categorias fora dos totais mês a mês. O que saiu é guardado, o que entrou é retirado; o rendimento vem embutido e não se separa.

## Consequências

- Migração 0088 e exportação v66. Quem deve, o motivo e o nome do lançamento são cifrados e entram na troca da chave.
- Apagar um lançamento apaga o lembrete e a ligação dele. Desfazer a divisão tira o item da lista sem apagar o lembrete.
- O dinheiro de um avulso que cai na conta ainda aparece em Conciliar: a pessoa responde "Já era meu".
