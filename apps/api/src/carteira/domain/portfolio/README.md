# carteira.domain.portfolio: carteira derivada do ledger

| Arquivo | Para que serve |
|---|---|
| `position.py` | `build_portfolio(lançamentos)` processa o ledger e devolve `PortfolioState` com as posições abertas (`Position`: quantidade, custo total, `average_cost` e `cost_pending`) e os resultados realizados (`SaleResult`: quantidade, valor líquido da venda `proceeds`, custo baixado `cost_basis`, `profit` e `cost_pending`). `replay(lançamentos)` reproduz o mesmo processamento passo a passo (`ReplayStep`: lançamento + resultado da venda, quando houver); é a base das séries no tempo. `apply_candidates(salvos, novos)` → `CandidateOutcome` (índices aceitos e recusados com motivo): usado na importação do extrato de Movimentação, que costuma começar no meio do histórico. |
| `classes.py` | `AssetClass` (Ações, FIIs, ETFs, BDRs, Tesouro Direto e Fundos em reais; Stocks, ETFs exterior e REITs em dólares; Renda fixa, Cripto, Saldo em conta e Outros nas duas), `classes_for(moeda)` (ordem de exibição por moeda), `require_class_for_currency` e `suggest_asset_class(ticker, moeda)`: em BRL, final 3 a 8 → Ações, 32/33/34/35/39 → BDRs, 11 → FIIs, salvo listas curtas de ETFs e units (ações); em USD, listas curtas de ETFs e REITs, o resto Stocks. É só sugestão: a escolha da pessoa vence. |
| `rebalance.py` | `validate_targets` (metas entre 0 e 100%, até 2 casas, somando 100%), `plan_contribution(atual, metas, aporte)` e `split_by_weights(atual, pesos, aporte, eligible=...)`. Ambos servem para qualquer chave (classe ou ativo). Dividem o aporte na proporção do que falta para cada item chegar à meta (só compra; item na meta ou acima recebe 0), em centavos que somam exatamente o aporte (maior resto). `split_by_weights` aceita pesos em qualquer escala e deixa de fora os não elegíveis (ativo acima do preço teto): o que faltava para eles não entra e o aporte vai para os outros; se nenhum elegível estiver abaixo da meta, segue os pesos; sem elegíveis, não divide nada. Testado com propriedades (hypothesis). |
| `metrics.py` | Números de uma posição além do preço médio. `total_return(mercado, aplicado, proventos)` → resultado com proventos e % sobre o valor aplicado (sem custo, sem %). `ceiling_gap_pct(teto, preço)` = (teto − preço) ÷ teto × 100 (positivo = abaixo do teto; moeda diferente = sem número). `dividends_per_share(proventos, since=..., until=..., quantity_now=...)` soma os proventos pagos entre as duas datas por ação: linhas do mesmo pagamento (data, tipo e data com; o extrato traz uma por corretora) somam valores e quantidades antes de dividir; sem a quantidade de alguma linha, usa a atual. `bazin_ceiling(dpa, yield_pct=6)` = DPA ÷ yield: só **sugestão** de preço teto pelo método Bazin; o teto vale o que a pessoa cadastrar. |
| `history.py` | `monthly_history(lançamentos, until)` → `MonthlyFlow` por mês e moeda: compras do mês (com custos), vendas pelo valor líquido e valor aplicado (custo das posições abertas no fim do mês; vendas baixam o custo, não o valor da venda). Subscrição conta como aporte; bonificação só sobe o valor aplicado. Meses sem negócio repetem o valor aplicado. |
| `valuation.py` | `value_positions(posições, cotações)` → `ValuedPosition` com valor de mercado (quantidade × cotação), resultado não realizado (valor de mercado − custo) e percentual (só com custo positivo). Sem cotação, ou cotação em outra moeda, a posição fica sem dados de mercado. `ValuedPosition.current_value` = valor de mercado ou, sem cotação, o custo. `allocation_weights(valuadas)` → % de cada ativo no valor atual da sua moeda (BRL e USD somam 100% cada, sem câmbio). |

## Regras do `build_portfolio`

| Lançamento | Efeito |
|---|---|
| Compra | Quantidade += q; custo total += preço × q + custos da operação |
| Venda | Exige posição suficiente (venda a descoberto não é suportada). O preço médio **não muda**: baixa o custo proporcional (custo total × q ÷ quantidade) e registra o resultado = (preço × q − custos) − custo baixado. Vender tudo baixa o custo exato e fecha a posição. |
| Desdobro (`CorporateEvent`) | Quantidade += ações recebidas; custo total mantido. Exige posição (`NoPositionError`). |
| Grupamento (`CorporateEvent`) | Quantidade = a nova quantidade informada; custo total mantido. Exige posição. |
| Bonificação e subscrição | Quantidade += ações recebidas; custo += quantidade × custo unitário. Sem custo informado: entram a custo zero e marcam a posição e as vendas seguintes com `cost_pending` até a posição zerar. Podem abrir posição. |
| Desdobramento/grupamento (`Split`) | Quantidade × `to_quantity` ÷ `from_quantity` (multiplica antes de dividir: exato quando divisível; 300 ações em grupamento 3:1 viram exatamente 100); custo total mantido. Sem posição, é ignorado. |

- **Ordem:** por data; na mesma data, eventos corporativos (data-ex) vêm antes das negociações, então uma compra na data-ex não é multiplicada.
- **Day trade recusado:** compra e venda do mesmo ticker no mesmo dia disparam `UnsupportedOperationError`. Sem isso o resultado dependeria da ordem de importação (a B3 não informa a sequência intradiária). Várias compras, ou várias vendas, no mesmo dia são aceitas em qualquer ordem.
- **Moeda:** enquanto a posição está aberta, compras e vendas precisam estar na moeda dela (`CurrencyMismatchError`); depois de zerada, a posição pode reabrir em outra moeda.
- **Precisão:** contas em `DOMAIN_DECIMAL_CONTEXT` (34 dígitos significativos, arredondamento bancário), independente do contexto de quem chama; arredondamento para centavos só na exibição.
- **Imutável:** `PortfolioState` guarda uma cópia somente leitura das posições.
- **Eventos no mesmo dia:** ordem fixa por tipo (grupamento, desdobro, bonificação, subscrição), antes das negociações; a ordem vinda do banco não muda o resultado. Grupamento que não reduz a quantidade é recusado.
- **Importação tolerante (`apply_candidates`):** separação por ativo numa passada só; a decisão candidato a candidato tem um orçamento de trabalho para a importação inteira (somado entre os ativos, `MAX_RECHECK_WORK`). candidatos em day trade são recusados; um candidato que não cabe (venda maior que a posição, evento sem posição) é recusado e o resto segue; um candidato que faria um lançamento **salvo** deixar de caber também é recusado. Cada ativo é verificado em separado; ledger salvo inconsistente levanta o erro.

## Invariantes verificadas por teste de propriedade

Cenários gerados: compras em dias distintos, depois uma sequência de vendas parciais e desdobramentos/grupamentos com proporções inteiras quaisquer (inclusive inexatas, como 3:1 e 7:3) e, no fim, a venda do saldo.

- A quantidade acompanha o modelo: compras − vendas, escalada pelos eventos.
- O preço médio nunca é negativo e só muda com desdobramentos/grupamentos, nunca com vendas.
- Vender o saldo fecha a posição, e a soma do custo baixado em todas as vendas é igual ao custo comprado.
- A ordem das compras no mesmo dia não muda a posição.
