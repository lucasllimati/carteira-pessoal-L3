# Conector: Excel de Movimentação da B3 (extrato completo)

| Item | Detalhe |
| --- | --- |
| Fonte | Área do Investidor da B3 → Extratos → Movimentação → baixar em Excel (`.xlsx`). Planilhas que juntam vários anos (com colunas extras, como "Ticket") também servem, em qualquer ordem de linhas |
| Tipo | Arquivo enviado pela pessoa (`POST /imports`); nada sai do computador |
| O que entra | Compras e vendas (liquidações), eventos (desdobro, grupamento, bonificação, subscrição), leilões de fração, proventos e aportes/resgates de renda fixa e Tesouro |
| Detecção | `parse_file` olha o cabeçalho: ter "Entrada/Saída" e "Movimentação" = este relatório; senão, Negociação |

## Regras por linha

As regras saíram da leitura **estrutural** de um extrato real (só tipos de linha, contagens e razões, localmente). Nenhum valor real está no repositório; os testes usam planilhas sintéticas.

| Movimentação (e lado) | Vira | Regra |
| --- | --- | --- |
| Dividendo, Juros Sobre Capital Próprio, Rendimento (crédito, inclusive "- Transferido") | Provento (`IncomeEvent`) | Valor da Operação, até 2 casas |
| Transferência - Liquidação com preço | Compra (crédito) ou venda (débito) | Data de **liquidação**, preço unitário, custos zero (o extrato não traz corretagem nem emolumentos) |
| Transferência - Liquidação **sem** preço (débito) | Nada | Ações saindo para empréstimo (aluguel): continuam suas |
| Crédito com preço que devolve o empréstimo | Nada | Primeiro crédito com preço do mesmo ativo e quantidade, depois da saída, com linha "Empréstimo" da mesma quantidade até 3 dias antes |
| Desdobro (crédito) | `CorporateEvent` split | Quantidade = ações recebidas |
| Grupamento (crédito) | `CorporateEvent` reverse_split | Quantidade = nova quantidade total (linhas do mesmo dia e ativo somadas) |
| Bonificação em Ativos (crédito) | `CorporateEvent` bonus | Custo **pendente** (a companhia informa o valor; o extrato não) |
| Atualização (crédito) | `CorporateEvent` subscription | Recibo de subscrição convertido em ações/cotas; custo **pendente** |
| Leilão de Fração (crédito com preço) | Venda da fração | Na data do leilão |
| APLICAÇÃO, COMPRA / VENDA, Compra (produto sem código de negociação) | Aporte (`FixedIncomeMovement`) | Valor da Operação; classe Tesouro Direto se o produto começa com "Tesouro", senão Renda fixa |
| VENCIMENTO, RESGATE ANTECIPADO, Resgate (idem) | Resgate | Valor da Operação; **sem valor** (a B3 manda o vencimento zerado) vira encerramento |
| Códigos de direito ou recibo (finais 1, 2, 9, 10, 12 a 15) | `RightsMove` (ADR 0030), fora do ledger | Direito de Subscrição (crédito) = recebido; liquidação com preço = compra ou venda; Cessão de Direitos (débito) = venda; Direitos de Subscrição - Exercido e - Não Exercido (débito); Recibo de Subscrição (crédito); Atualização (débito) = convertido. O resto dessas linhas (pedidos "Solicitada", transferências, sentido inesperado) é contado como "Direitos e recibos de subscrição" |
| Reembolso (crédito, com código e valor) | Provento marcado como reembolso de ação alugada | Tipo pelo rótulo; sem ele, o do provento do mesmo ativo e dia. O nome da linha veio da leitura estrutural de um extrato; falta conferir o texto com o dono (dúvida 23) |
| Fração em Ativos, Empréstimo, Transferência (custódia), Cessão de Direitos e o resto | Nada | Contados por tipo em `skipped` e mostrados no resultado da importação |

**Corretora:** a coluna `Instituição` (opcional) vai nas compras e vendas com o nome curto quando conhecida; só informa, não entra em conta nenhuma.

## Erros de linha

- Provento sem código de negociação ou sem valor; valor com mais de 2 casas.
- Compra/venda ou leilão sem preço; quantidade com mais de 10 casas; preço com mais de 8.
- Evento sem quantidade; aporte de renda fixa sem valor.
- Arquivo hostil, sem as colunas ou corrompido: erro do arquivo inteiro, sem trechos do conteúdo (`xlsx.py`).

## Limitações

- Data de liquidação, não do pregão, e sem custos: para preço médio com corretagem (e, no futuro, IR), importe também as notas ou o Excel de Negociação. A aplicação reconhece o mesmo negócio nas duas fontes, inclusive quando a B3 junta os negócios do dia numa liquidação só, e passa a usar a data do pregão (`application/reconcile.py`).
- Renda fixa: o sentido vem de Entrada/Saída. "COMPRA / VENDA" aceita os dois (crédito = aporte, débito = resgate); os outros rótulos só o sentido esperado (aplicação em débito, por exemplo, vira erro de linha).
- Empréstimo de ações: devolução parcial (saem 100, voltam 50 + 50) e compra real da mesma quantidade logo depois do início de um empréstimo podem ser confundidas com a volta. Confira em Lançamentos se usar aluguel de ações. Quando a saída também vem com preço, o par vira venda e compra iguais, e a central pergunta se foi empréstimo (`round_trip`).
- Bonificação de ações emprestadas: enquanto estão fora da custódia, a bonificação pode vir somada na devolução, sem linha "Bonificação em Ativos". Aí a volta tem quantidade diferente da saída e pode entrar como compra: exclua essa compra e lance a bonificação em Lançamentos → Eventos ("Buscar eventos" já traz a quantidade).
- Grupamento: a quantidade da B3 é a nova quantidade total. Linhas do mesmo dia somam (instituições diferentes no extrato consolidado); se uma delas tiver problema, o grupamento inteiro é descartado. Com extratos separados por instituição, o segundo grupamento substituiria o primeiro: use o consolidado. Grupamento que não reduz a quantidade é recusado.
- Células numéricas passam pelos mesmos limites do texto (infinito, NaN e números gigantes viram erro de linha); textos de Produto e Movimentação perdem caracteres invisíveis e de controle antes de virar nome ou chave.
- Custo de bonificação e subscrição: a pessoa informa em Lançamentos → Eventos.
- Evento que a pessoa já lançou (à mão ou por "Buscar eventos") não entra de novo quando as ações inteiras são as mesmas: a linha dela ganha a fração do extrato (ADR 0031). Com outra quantidade entram os dois, com aviso.
- Ainda não entram: aluguel recebido (Empréstimo com valor), reembolso sem código ou valor, resgate de cotas de fundo listado e incorporações. Direitos e recibos entram só na posição de direitos (sem preço médio; a venda de direitos entra no IR mensal, caso direitos-001); o extrato não traz o preço de subscrição.
- A chave de deduplicação não usa a instituição: exporte o extrato consolidado da B3.

| Arquivo | Para que serve |
| --- | --- |
| `parser.py` | `parse_b3_movimentacao(conteúdo)` → `ParseResult` com `trades`, `events`, `income`, `fixed_income`, `rights` (direitos e recibos), `skipped`, `errors` e as linhas de origem (`trade_lines`, `event_lines`). |
| `__init__.py` | Marca o pacote. |

Testes: `tests/adapters/connectors/test_b3_movimentacao.py` (proventos), `test_b3_movimentacao_positions.py` (negócios, empréstimo, eventos, frações, direitos, renda fixa) e `test_xlsx_hardening.py`.

A saída sem preço cuja volta não está no arquivo vai em `ParseResult.loans` e é guardada em `loan_exits` (ADR 0049): uma compra igual depois, neste ou em outro arquivo, vira a pergunta `loan_return` na central.
