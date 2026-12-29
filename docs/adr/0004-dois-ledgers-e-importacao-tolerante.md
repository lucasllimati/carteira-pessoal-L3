# 0004. Dois ledgers e importação tolerante do extrato de Movimentação

- **Status:** Aceito
- **Data:** 2026-11-18
- **Decisores:** dono do projeto

## Contexto

- **Patrimônio sem código na bolsa.** Até aqui o patrimônio vinha só de negociações com código (ações, FIIs, ETFs). A pessoa quer centralizar também CDB, Tesouro, fundos, cripto e saldo em conta, que não têm cotação nem preço por unidade conhecido. Quer ainda separar a reserva de emergência do patrimônio e acompanhar quanto ela rende.
- **Extrato de Movimentação da B3.** É o arquivo que a pessoa já tem e que cobre vários anos (proventos, liquidações, eventos e renda fixa). Ele traz a data de **liquidação**, não traz custos e começa no meio do histórico: há ações vindas de outra corretora e há empréstimo de ações. Validar o ledger inteiro de forma estrita recusaria o arquivo todo por uma venda sem compra anterior.

## Decisão

- **Ledger de negociações por quantidade.** Compras, vendas e eventos corporativos (`CorporateEvent`: desdobro, grupamento, bonificação, subscrição) derivam posição e preço médio.
  - Eventos usam a quantidade como a B3 mostra.
  - Bonificação e subscrição sem custo informado entram com custo zero e marcam a posição (`cost_pending`). A pessoa completa o custo depois, sem editar derivados.
- **Ledger de investimentos por valor.** `holdings` + `holding_entries`: aporte, resgate, saldo informado e encerramento.
  - O valor atual e o rendimento saem dos saldos.
  - Resgate acima do valor é rendimento.
  - O encerramento zera sem inventar rendimento (vencimento com valor zerado no extrato).
- **Reserva de emergência.** É uma marca no investimento por valor. Os marcados ficam fora do patrimônio, das classes, das metas e do plano de aporte. A meta é custo mensal × meses.
- **Importação tolerante só no extrato de Movimentação** (`apply_candidates`).
  - O que não fecha com o ledger salvo é recusado com linha e motivo, e o resto entra: venda sem compra, desdobro sem posição, ou algo que quebraria um lançamento salvo.
  - Um lançamento salvo nunca é descartado.
  - Negociação e CSV continuam estritos.
- **Casamento entre fontes.**
  - **Regra:** uma liquidação (Movimentação) e um negócio de outra fonte são o mesmo quando batem ativo, lado, quantidade, preço e moeda, com o pregão até 7 dias antes da liquidação. Também casam por soma, quando a B3 junta os negócios do mesmo pregão numa liquidação.
  - **Efeito:** cada lançamento casa uma vez, nas duas ordens de importação. Quando a fonte com a data do pregão chega depois, o lançamento salvo passa a usar essa data e os custos dela, porque a data do pregão é a que vale para o IR. Sem par, mas com o mesmo ativo e lado na semana, a importação avisa que pode haver duplicata.

## Alternativas consideradas

| Alternativa                                         | Por que não                                                                                                                    |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Renda fixa como negociação (quantidade × PU)        | Exige PU diário e indexador para valorizar; a pessoa só sabe o saldo no app do banco. Saldo informado é o dado que existe.     |
| Calcular o rendimento da renda fixa (CDI, IPCA)     | Precisa de séries de índices e das regras de cada título; fica para depois, como comparação.                                   |
| Reserva como classe de ativo                        | Misturaria a reserva nas metas e no plano de aporte. Uma marca permite reserva em qualquer classe (conta, CDB, Tesouro Selic). |
| Ignorar liquidações da Movimentação (só Negociação) | Era o comportamento anterior; deixava a carteira vazia para quem só tem o extrato.                                             |
| Recusar o extrato inteiro se algo não fecha         | O extrato quase sempre começa no meio do histórico; nada entraria.                                                             |
| Deduzir a data do pregão (liquidação − D+2)         | Exigiria calendário de feriados e varia no tempo; a data de liquidação fica documentada como limitação.                        |

## Consequências

- **Positivas:**
  - patrimônio completo;
  - reserva separada com rendimento;
  - o extrato da B3 sozinho monta a carteira;
  - duas fontes juntas não duplicam;
  - o que não entrou é explicado linha a linha.
- **Negativas / custos:**
  - preço médio do extrato sem corretagem e com data de liquidação;
  - rendimento da renda fixa depende de a pessoa informar o saldo;
  - custo de bonificação e subscrição depende da pessoa;
  - o casamento por soma não cobre liquidações que juntem pregões diferentes;
  - a classificação fiscal do leilão de frações segue em aberto (dúvida 6).
- **Revisar quando:**
  - houver notas de corretagem (custos e data do pregão);
  - houver cotações de renda fixa ou índices (CDI);
  - o motor de IR precisar da data do pregão;
  - aparecer um caso real de liquidação agregada.
