# 0046. Open Finance pela Pluggy, com as chaves de cada pessoa

- **Status:** aceito
- **Data:** 2026-12-27

## Contexto

O extrato entrava por arquivo ou digitado. O dono pediu o Open Finance em 2026-12-27, sabendo que os dados passam por outra empresa, e pediu para começar em 01/12/2026, sem trazer o histórico. A Pluggy é gratuita para uso pessoal: até 5 conexões, só do CPF de quem abre a conta, com até 12 meses de lançamentos e autorização de um ano (páginas oficiais lidas em 2026-12-27).

## Decisão

1. **Desligado até a pessoa ligar.** Em Finanças → Bancos ela cola as próprias chaves e aceita o envio. Cada familiar usa a conta Pluggy dele: não há chave da instalação no `.env`.
2. **Chaves no banco, cifradas com a chave da pessoa** (`finance_bank_access`), como o segredo do 2FA. Nunca voltam numa resposta, em log, na auditoria nem na exportação. São conferidas na Pluggy antes de guardar.
3. **Só leitura e host fixo.** `POST /auth`, `GET /items/{id}`, `GET /accounts` e `GET /v2/transactions`. O app não cria, renova nem apaga conexões: isso é feito no site da Pluggy.
4. **Cada conta ligada tem um começo** (`finance_bank_links.since`). Nada de antes é pedido nem gravado, na carga ou nas atualizações. A tela sugere 01/12/2026.
5. **A mesma importação do arquivo.** Os lançamentos viram um `OfxStatement` e passam pelas mesmas regras, categoria de sempre, recorrentes e casamento com o que já está no app. A origem é `bank`.
6. **Conta nova fecha com o banco:** saldo inicial = saldo de hoje menos o que se mexeu desde o começo. Cartão começa em zero.
7. **Pendentes:** no cartão, a compra da fatura aberta entra, e o lançamento acompanha se o valor ou o dia mudarem ao confirmar (menos em mês fechado ou valor já ligado). Parcela futura e agendamento em conta ficam de fora.
8. **Atualiza ao abrir Finanças**, se a última leitura tem mais de 12 horas, ou no botão. Cada leitura volta 60 dias além da última que deu certo, então uma falha longa não deixa buraco.
9. **Prévia antes de ligar (2026-12-27).** `POST /finance/bank/preview` liga de verdade dentro de um ponto de retorno do banco de dados e desfaz: mostra o que entraria, com as mesmas regras, e nada fica gravado.
10. **Uma pergunta por dia (2026-12-27).** Para quem ligou os avisos no celular, o servidor pergunta à Pluggy só se a autorização vale (`GET /items/{id}`). Não traz lançamentos: isso continua só com a tela aberta.
11. **Investimentos, só para comparar (2026-12-27).** `POST /finance/bank/investments` lê `/investments` no clique e devolve a diferença de quantidade. Nada é gravado: a posição continua vindo do ledger. Falta conferir com um banco de verdade se o acesso pessoal entrega investimentos.

## Consequências

- Migração 0094 e exportação v72 (a exportação lista as ligações, sem chaves nem códigos).
- Desligar apaga as chaves e as ligações daqui; os lançamentos ficam. Os dados guardados na Pluggy são apagados no site dela, e a tela avisa.
- Reconectar um banco na Pluggy troca os códigos: a pessoa liga de novo, e o casamento por dia e valor evita repetir.
- Para desfazer uma carga, primeiro se desliga a conta: ligada, ela traria tudo de volta.
- Uma compra que o banco cancela antes de confirmar não some sozinha: a pessoa a exclui.
- A documentação da Pluggy não diz a unidade do saldo. O app lê em reais, e a tela mostra o saldo antes de ligar para a pessoa conferir.

## Alternativas

- **Chave da instalação no `.env`:** a conta gratuita vale para um CPF só, e quem administra teria acesso ao extrato de todos.
- **Buscar por agendamento, com o app fechado:** o servidor é o computador do dono e a Pluggy lê o banco uma vez por dia; abrir a tela basta.
- **Avisos por webhook:** exigem endereço público.
