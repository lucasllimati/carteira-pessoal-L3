# 0053. Caixinhas: cadastro da pessoa e total do banco por taxa

- **Status:** aceito
- **Data:** 2026-12-28

## Contexto

O dono guarda dinheiro em caixinhas do Nubank e queria acompanhar o saldo sozinho, com nome e descrição, e poder pôr o saldo atualizado. Pelo Open Finance (ADR 0046) cada depósito chega como um CDB da Nu Financeira, com a taxa e os valores, mas sem o nome nem o código da caixinha.

## Decisão

1. **A caixinha é um investimento de renda fixa** marcado (`holdings.is_box`), com descrição. Reaproveita saldo, rendimento, projeção pela taxa, reserva de emergência, lixeira e patrimônio. O que já estava em Renda fixa pode virar caixinha.
2. **O saldo é da pessoa.** Ela informa o de hoje e o que guardou ou tirou desde o último: sem isso o depósito viraria rendimento. Entre um e outro, o cartão mostra a estimativa pela taxa.
3. **O total do banco fica à parte** (`finance_bank_boxes`), somado por taxa e trocado a cada leitura boa. Se a leitura falha, fica o de antes, com a data.
4. **O app compara, não distribui.** Só quando há uma caixinha naquela taxa ele oferece "Usar este saldo", que abre a atualização com o valor do banco: a pessoa diz quanto da diferença ela guardou, e o resto é rendimento.
5. **Compara pelo bruto** (`amount`, antes do imposto), porque a projeção é bruta. O líquido (`balance`) aparece ao lado. Diferença de até R$ 1,00 é arredondamento da estimativa.
6. **De qualquer banco** (2026-12-28): a caixinha diz em que banco está, e a lista soma por banco. A comparação com a leitura vale só para as do Nubank. Para os outros, o saldo é o da pessoa: a leitura não separa cofrinho de CDB comum.
7. **O que o banco mostra vira caixinha num toque**, com a taxa e o que ainda falta. A divisão entre várias da mesma taxa continua sendo da pessoa.

## Alternativas

- **Gravar o saldo do banco sozinho na caixinha:** com mais de uma na mesma taxa, o app inventaria a divisão.
- **Criar uma caixinha para cada depósito:** seriam dezenas, sem relação com as da pessoa.

## Consequências

- Migração 0103 e exportação v80.
- Um CDB comum do Nubank entra no total do banco: não há campo que o separe. A tela avisa.
- A sincronização faz uma leitura a mais por conexão.
