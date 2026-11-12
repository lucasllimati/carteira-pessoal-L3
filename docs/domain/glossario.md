# Glossário (PT-BR ↔ código)

| Termo | Código | Definição |
|---|---|---|
| Ativo | `Asset` | Instrumento negociável (ticker, título, fundo) |
| Classe de ativo | `AssetClass` | `stock_br`, `fii`, `fiagro`, `etf_br`, `etf_fixed_income`, `bdr`, `stock_us`, `reit`, `etf_foreign`, `treasury`, `fixed_income`, `fund` |
| Lançamento | `Transaction` | Compra, venda, subscrição, transferência de custódia |
| Ledger | `ledger` | Conjunto de lançamentos canônicos; fonte da verdade |
| Posição | `Position` | Quantidade e custo de um ativo numa data (derivado) |
| Preço médio (PM) | `average_cost` | Custo médio por unidade, com custos de aquisição |
| Provento | `IncomeEvent` | Dividendo, JCP, rendimento, amortização |
| Data-com | `record_date` | Último dia com direito ao provento |
| Data de pagamento | `payment_date` | Dia do crédito |
| Evento corporativo | `CorporateAction` | Desdobramento, grupamento, bonificação, amortização |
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
