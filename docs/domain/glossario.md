# Glossário (PT-BR ↔ código)

| Termo | Código | Definição |
| --- | --- | --- |
| Ativo | `Asset` | Instrumento negociável (ticker, título, fundo) |
| Classe de ativo | `AssetClass` | `stock_br`, `fii`, `fiagro`, `etf_br`, `etf_fixed_income`, `bdr`, `stock_us`, `reit`, `etf_foreign`, `treasury`, `fixed_income`, `fund` |
| Lançamento | `LedgerEntry` | Qualquer registro do ledger: negociação (`Trade`) ou evento corporativo (hoje só `Split`) |
| Negociação (compra/venda) | `Trade` / `TradeSide` (`buy`, `sell`) | Operação executada com data, ticker, quantidade, preço unitário e custos |
| Valor bruto | `gross_value` | Preço unitário × quantidade, sem custos |
| Custos da operação | `fees` | Corretagem + emolumentos + taxa de liquidação (somados ao custo na compra, abatidos na venda) |
| Desdobramento / grupamento | `Split` (`from_quantity`, `to_quantity`) | Cada `from_quantity` ações viram `to_quantity` (desdobramento 1:2 → 1, 2; grupamento 3:1 → 3, 1), mantendo o custo total |
| Day trade | `UnsupportedOperationError` | Compra e venda do mesmo ativo no mesmo dia; por ora recusado pelo motor de posição |
| Data-ex | `ex_date` | Primeiro dia em que o ativo negocia já sem o direito/na nova quantidade |
| Ledger | `ledger` | Conjunto de lançamentos canônicos; fonte da verdade |
| Posição | `Position` | Quantidade e custo de um ativo numa data (derivado) |
| Preço médio (PM) | `average_cost` | Custo médio por unidade, com custos de aquisição |
| Carteira calculada | `PortfolioState` | Posições abertas + resultados realizados, derivados do ledger por `build_portfolio` |
| Resultado realizado | `SaleResult` (`profit`) | Lucro/prejuízo de uma venda = valor líquido (`proceeds`) − custo baixado (`cost_basis`) |
| Dinheiro / moeda | `Money` / `Currency` | Valor `Decimal` sempre acompanhado da moeda (BRL, USD) |
| Provento | `IncomeEvent` | Dividendo, JCP, rendimento, amortização |
| Data-com | `record_date` | Último dia com direito ao provento |
| Data de pagamento | `payment_date` | Dia do crédito |
| Evento corporativo | `Split` (hoje); bonificação, amortização e subscrição (futuros) | Evento da empresa que altera quantidade ou custo da posição, com efeito na data-ex |
| Nota de corretagem | `BrokerageNote` | Documento da corretora com operações e taxas do pregão |
| Corretagem / emolumentos / taxa de liquidação | `brokerage_fee` / `exchange_fee` / `settlement_fee` | Custos da operação |
| IRRF ("dedo-duro") | `withheld_tax` | Imposto retido na fonte |
| Apuração mensal | `MonthlyTaxAssessment` | Resultado e IR por categoria no mês |
| Prejuízo a compensar | `loss_carryforward` | Saldo negativo acumulado por categoria |
| DARF | `Darf` | Guia de recolhimento (código, competência, vencimento, valor) |
| Bens e Direitos | `AssetDeclaration` | Item do IRPF (grupo, código, situação 31/12) |
| PTAX | `FxRate` (`ptax_buy`/`ptax_sell`) | Taxa de câmbio oficial do BCB |
| Conta | `Account` | Conta corrente, poupança, carteira, corretora |
| Cartão / fatura | `CreditCard` / `Statement` | Cartão de crédito e fatura mensal |
| Movimentação | `CashEntry` | Entrada/saída na central financeira |
| Categoria | `Category` | Classificação de gasto/receita (com subcategoria) |
| Regra de categorização | `CategoryRule` | Padrão de descrição → categoria |
| Orçamento | `Budget` | Limite mensal por categoria |
| Importação | `Import` | Execução de uma importação (arquivo/conector), com status e conciliação |
| Chave de deduplicação | `dedupe_key` | Hash que garante idempotência |
| Número mágico | `magic_number` | Quantas unidades de um ativo é preciso ter para o rendimento delas comprar mais uma: preço ÷ rendimento por unidade, arredondado para cima |
| Meta por ativo | `AssetGoal` (`asset_goals`) | Quantidade ou valor de mercado a alcançar num ativo, em etapas |
| Visão da família | `PortfolioShare` (`portfolio_shares`) | Acesso só de leitura a uma carteira, dado a outra conta do app |
