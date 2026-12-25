# Fiscal

Do lançamento ao DARF e ao IRPF. [Todos os fluxos](README.md).

## Fiscal

```mermaid
flowchart LR
  LED[(ledger)] --> PM[preço médio com custos]
  PM --> VEN[vendas do mês por categoria]
  VEN --> ISE{isenção aplicável?}
  ISE -->|sim| ISEN[rendimento isento]
  ISE -->|não| RES[resultado − prejuízo acumulado]
  RES --> IR[IR devido − IRRF]
  IR --> DARF{≥ mínimo?}
  DARF -->|sim| GUIA[demonstrativo DARF]
  DARF -->|não| ACU[acumula para o mês seguinte]
  LED --> POS31[posição em 31/12 a custo] --> BD[IRPF: Bens e Direitos]
  ISEN & GUIA --> REN[IRPF: rendimentos e renda variável]
  LED --> USD[negócios e proventos em dólar] --> PTX[PTAX de cada data] --> EXT[exterior: 15% no ano]
```

- Cada regra tem vigência e fonte legal (`domain/tax/rules.py`, validadas em 20/11/2026; ADR 0007). O IR é **recalculado** do ledger a cada consulta (`GET /tax/monthly`, `GET /tax/irpf`); só o prejuízo de antes do primeiro lançamento é guardado. Dúvidas abertas e o que o app faz com cada uma: [fiscal/duvidas.md](../fiscal/duvidas.md).
- Venda com a data de liquidação do extrato marca o mês como estimativa; importar o Excel de Negociação traz o pregão e tira a marca. Vencimento do DARF pelo mês do pregão e com fechamentos bancários: nunca depois do real.
- Tela `/imposto`: aba **Mensal** (termômetro dos R$ 20 mil, DARF a vencer e vencidos, prejuízo a compensar, meses) e aba **Declaração** (Bens e Direitos como ficha por ativo: tabela comparativa, campos na ordem do programa com CNPJ e razão social do Cadastro, proventos do ano por código e histórico de 31/12 por ano; para declarar conferindo o valor, com renda fixa e Tesouro pelo valor aplicado em 31/12 dos dois anos, caso irpf-007, e o JCP a receber em 31/12 como lembrete sem código, dúvida 30; rendimentos por código, renda variável do ano).
- **E se eu vender?** (botão em Posições e na página do ativo): `POST /tax/simulate-sale` apura o mês sem e com uma venda de hoje, na memória, e mostra resultado, imposto a mais, quanto sobra e o novo peso. Nada é gravado. Fora da carteira principal e no exterior, só o resultado e o motivo. Para ações, o simulador e a Visão geral (no mês em que houve venda) dizem quanto ainda cabe no limite de isenção.
- **O que falta para declarar** (topo da aba Declaração): lista o que já está pronto (bens, rendimentos, vendas), o que conferir (custo ou CNPJ que falta, guia sem pagamento, renda fixa, exterior) e os papéis para juntar, que a pessoa marca só naquele navegador. O pacote do contador também leva o prejuízo a compensar, o IRRF que sobrou, o aluguel de ações e o exterior.
- **Prejuízo que pode ser usado** (botão ao lado do prejuízo a compensar, na aba Mensal): `POST /tax/loss-use` simula a venda de cada posição no negativo da carteira principal, uma de cada vez, com a cotação que a tela já tem. Mostra se o imposto do mês cai, se o prejuízo fica para depois ou se a venda passa do limite de isenção e o imposto sobe. Só informa: não é recomendação de venda.
- **Venda com o custo incompleto** (falta uma compra ou o custo de uma bonificação; caso custos-002): a parte que falta conta como zero, e o app avisa antes de a pessoa pagar ou declarar. As três abas do imposto abrem com a lista e o link para corrigir, e "a conferir" aparece ao lado do DARF (Mensal, Visão geral, Agenda, Fechamento, relatório anual), do lucro isento, do imposto do exterior e no pacote do contador. Também ficam marcados os meses das vendas anteriores do mesmo ativo (a compra que falta pode ser de antes delas) e os seguintes que usam o mesmo prejuízo. Lançada a compra, os avisos somem.
- **DARF pago:** cada mês mostra a situação (a pagar, vencido sem pagamento, pago, pago a menor). A pessoa marca o DARF como pago com a data e os valores da guia (principal, multa e juros: o app não calcula atraso). Um selo no menu e um cartão na Visão geral avisam quando há DARF a pagar ou vencido.
- **Exterior** (aba **Exterior (anual)**, `GET /tax/foreign`, Lei 14.754/2023):
  - ações, ETFs e REITs em dólar da carteira principal, cada venda e provento em dólar e em reais;
  - custo pela PTAX de venda do dia da compra e venda pela do dia da venda;
  - perda levada aos anos seguintes uma vez; 15% no ajuste anual;
  - o imposto retido lá fora (informado no provento em dólar) convertido pela PTAX de compra e abatido até o que o provento acrescenta. Caso exterior-001.
  - **Bens e Direitos do exterior:** cada ativo com o grupo 03, código 01, o país, a situação em 31/12 dos dois anos em reais (cada compra pela PTAX de venda do dia dela) com o dólar ao lado e a discriminação para copiar; ETF e REIT com aviso de conferir o código. A aba IRPF aponta para cá. Caso exterior-002.
- Casos documentados em `docs/fiscal/casos/`, cada um com teste `@pytest.mark.fiscal`; o agente `tax-validator` revisa.

## Aluguel de ações

Em **Aluguel de ações** a pessoa envia as notas de empréstimo em PDF (com a senha, se houver). Cada contrato liquidado vira um registro da carteira em uso (`POST /imports/lending-notes`); a mesma nota não entra duas vezes e o PDF não é guardado. A tela mostra o que segue emprestado (quantidade atual da última nota de cada contrato), o rendimento por ativo nos últimos 12 meses e por ano; os prazos dos contratos abertos entram na Agenda. Uma nota enviada por engano pode ser apagada inteira. **Não mexe na posição** (as ações emprestadas continuam contando) nem nos proventos. Desde 21/12/2026, o Imposto de renda anual mostra o líquido da remuneração de quem emprestou, pelo ano da liquidação, na ficha de tributação exclusiva/definitiva, sem código sugerido (imposto retido na fonte e definitivo; caso aluguel-001). O reembolso de proventos pago pelo tomador ainda não entra (dúvida 23).
