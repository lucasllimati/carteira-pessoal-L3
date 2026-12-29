# Glossário (PT-BR ↔ código)

Nomes conferidos no código em 2026-12-07. Classes de domínio ficam em `apps/api/src/carteira/domain/`; tabelas, em [modelo-de-dados.md](../architecture/modelo-de-dados.md).

## Investimentos

| Termo | Código | Definição |
| --- | --- | --- |
| Carteira | `portfolios` (`is_main`) | Conjunto de investimentos de uma pessoa; a principal é a do imposto e da reserva (ADR 0009) |
| Classe de ativo | `AssetClass` | `acoes`, `fiis`, `etfs`, `bdrs`, `stocks`, `etfs_exterior`, `reits`, `renda_fixa`, `tesouro`, `fundos`, `cripto`, `caixa`, `outros`; sugerida pelo código (`suggest_asset_class`; cripto conhecida, como BTC ou ETH-USD, vira `cripto` nas duas moedas) e editável |
| Lançamento | `LedgerEntry` | Qualquer registro do ledger: `Trade`, `Split` ou `CorporateEvent` |
| Negociação (compra/venda) | `Trade` / `TradeSide` (`buy`, `sell`) | Operação com data, ticker, quantidade, preço unitário (`unit_price`) e custos (`fees`) |
| Custos da operação | `fees` | Corretagem, emolumentos e taxa de liquidação somados (somados ao custo na compra, abatidos na venda) |
| Desdobramento / grupamento | `Split` (`from_quantity`, `to_quantity`) | Cada `from_quantity` ações viram `to_quantity`, mantendo o custo total |
| Evento corporativo | `CorporateEvent` / `CorporateEventKind` (`split`, `reverse_split`, `bonus`, `subscription`) | Evento da empresa que muda a quantidade; bonificação e subscrição ficam com custo a informar (`cost_pending`) |
| Day trade | `SaleResult.day_trade`, `TaxPool.DAY_TRADE` | Compra e venda do mesmo ativo no mesmo dia, em reais; a quantidade casada fica fora do preço médio e tem apuração própria (20%). No exterior não há day trade (caso exterior-003) |
| Data-ex / data-com | `ex_date` | No provento, a data com usada para saber a quantidade com direito |
| Ledger | `build_portfolio` | Lançamentos canônicos, a fonte da verdade; posição, PM e IR são derivados dele |
| Posição | `Position` | Quantidade e custo total de um ativo (derivado) |
| Preço médio (PM) | `Position.average_cost` | Custo médio por unidade, com custos de aquisição |
| Carteira calculada | `PortfolioState` | Posições abertas e vendas realizadas, derivadas do ledger por `build_portfolio` |
| Resultado realizado | `SaleResult` (`proceeds`, `cost_basis`) | Lucro ou prejuízo de uma venda: valor líquido menos o custo baixado |
| Dinheiro / moeda | `Money` / `Currency` | Valor `Decimal` sempre com a moeda (BRL, USD) |
| Investimento pelo valor | `holdings` / `HoldingEntry` (`deposit`, `withdrawal`, `balance`, `close`) | Renda fixa, Tesouro, fundos, cripto e saldo acompanhados pelo valor informado (ADR 0004) |
| Reserva de emergência | `ReserveGoal` / `is_emergency_reserve` | Meta em meses de custo; fica fora do patrimônio investido |
| Troca de código (de-para) | `ticker_aliases` | O código antigo passa a ser o novo, 1 para 1 (ADR 0013) |
| Preço teto | `user_asset_settings.ceiling_price` | Preço acima do qual a pessoa não quer comprar (sugestão Bazin) |
| Plano de aporte | `domain/portfolio/rebalance.py` | Quanto comprar por classe e por ativo para chegar às metas, sem vender |
| Limite de concentração | `concentration_limits` | % da carteira acima do qual um ativo ou uma classe é apontado |
| Meta no exterior | `portfolios.exterior_target_pct` | % da carteira que a pessoa quer no exterior; o resto é Brasil. Exterior é a região do cadastro: o que está em dólar e os BDRs, ou a escolha da pessoa (ex.: ETF da B3 que investe lá fora) |
| Aporte planejado × feito | `contribution_plans` / `monthly_contributions` | Combinado por mês contra o dinheiro novo do mês: compras e aplicações menos vendas e resgates, na bolsa e na renda fixa (reserva fora). Saldo de partida não é aporte. É o "aporte do mês" de todas as telas (Metas, Fechamento, simulador) |
| Número mágico | `magic_number` | Quantas unidades de um ativo é preciso ter para o rendimento delas comprar mais uma: preço ÷ rendimento por unidade, arredondado para cima |
| Meta por ativo | `asset_goals` / `GoalStep` | Quantidade ou valor de mercado a alcançar num ativo, em etapas |
| Lista de acompanhamento | `watchlist_items` | Ativos que a pessoa quer acompanhar antes de comprar |
| Visão da família | `portfolio_shares` | Acesso só de leitura a uma carteira, dado a outra conta do app (ADR 0018) |
| Convite | `invites` | Link de uso único, gerado pelo administrador, para abrir uma conta |

## Proventos e aluguel

| Termo | Código | Definição |
| --- | --- | --- |
| Provento | `IncomeEvent` / `IncomeKind` (`dividendo`, `jcp`, `rendimento`, `outro`) | Valor recebido de um ativo, com data de pagamento (`pay_date`) |
| Provento estimado | `AutoIncome` / origem `auto` | Calculado dos anúncios públicos da B3 pela quantidade na data com (ADR 0011) |
| Provento anunciado | `Announcement` / `income_announcements` | Anúncio guardado até a data com, para a agenda |
| Aluguel de ações | `LendingRecord` / `lending_settlements` | Contrato de empréstimo lido da nota: remuneração, IRRF e líquido; não altera a posição |

## Imposto

| Termo | Código | Definição |
| --- | --- | --- |
| Nota de corretagem | `BrokerageNote` / `brokerage_notes` | Nota SINACOR com os negócios do pregão, as despesas (`costs`) e o IRRF (`withheld`) (ADR 0017) |
| IRRF ("dedo-duro") | `withholding` | Imposto retido na fonte, das notas ou estimado pelas vendas |
| Grupo de apuração | `TaxPool` (`comum`, `fii`) | Operações comuns (ações, ETF e BDR) ou FII e Fiagro |
| Apuração mensal | `MonthTax` | Vendas, isenção, prejuízo, IRRF e DARF do mês, recalculados do ledger (ADR 0007) |
| Prejuízo a compensar | `loss_before` / `loss_used` / `loss_after` | Saldo negativo por grupo, usado nos meses seguintes |
| DARF | `MonthTax.darf` / `darf_payments` | Guia do mês (abaixo do mínimo passa para o seguinte); o pagamento é informado pela pessoa |
| Regra fiscal versionada | `Versioned` / `LegalSource` | Valor com vigência e fonte legal |
| Bens e Direitos | `DeclarationCode` (`domain/tax/irpf.py`) | Grupo e código do IRPF e a descrição pronta para copiar |

## Finanças (por pessoa, ADR 0014)

| Termo | Código | Definição |
| --- | --- | --- |
| Conta / cartão | `finance_accounts` / `AccountKind` (`checking`, `savings`, `cash`, `credit_card`) | Conta corrente, poupança, dinheiro ou cartão de crédito |
| Fatura | `Invoice` (`domain/finance/cards.py`) | Período do cartão pelo dia de fechamento e de vencimento |
| Lançamento de Finanças | `finance_transactions` | Entrada ou saída numa conta, com categoria, etiquetas (`tags`) e "conferido" (`reconciled`) |
| Transferência | `transfer_id` | Par de lançamentos entre contas da pessoa; não conta como gasto (pagamento de fatura também) |
| Categoria | `finance_categories` / `CategoryKind` (`expense`, `income`) | Classificação do lançamento; as neutras (`is_neutral`) ficam fora dos totais |
| Regra de categorização | `Rule` / `finance_rules` | Trecho da descrição (com conta e faixa de valor opcionais) → categoria |
| Orçamento | `finance_budgets` / `BudgetLine` | Limite mensal por categoria comparado ao gasto |
| Previsão | `finance_forecasts` / `Planned` / `Recurrence` | Gasto previsto, uma vez ou "a cada N meses", usado na projeção de 12 meses |
| Importação | `imports` / `finance_imports` | Uma execução de importação de arquivo, que pode ser desfeita |
| Chave de deduplicação | `dedupe_key` | Hash que garante idempotência das importações |

## Planejamento

| Termo | Código | Definição |
| --- | --- | --- |
| Patrimônio líquido | `NetWorthPoint` / `net_worth_by_month` | Investimentos (bolsa pelo custo, os pelo valor pelo valor), reserva e contas menos a dívida dos cartões; o histórico é ao fim de cada mês |
| Meta de patrimônio / renda passiva | `financial_goals` (`net_worth`, `passive_income`) | Valor a alcançar, com mês-alvo opcional |
| Objetivo | `objectives` | Meta com nome, valor e prazo, pelo saldo de uma conta ou pelo valor guardado informado |

## Métricas (um nome por conta)

Revisão geral de 2026-12-14, item 2: cada conta tem um nome só, e cada nome, uma conta só. Regra das palavras:

- **Resultado** é só das posições abertas, ainda sem vender.
- **Lucro nas vendas** é o que já foi vendido.
- **Ganho** é uma soma num período, sem o dinheiro novo.
- **Rentabilidade** é sempre porcentagem.
- **Patrimônio** inclui contas e cartões; **Investido** não.

O mesmo texto em palavras simples fica no "?" das telas (`apps/web/src/lib/glossary.ts`).

| Nome na tela | Conta | Onde sai |
| --- | --- | --- |
| Investido hoje | Bolsa pela cotação do dia (sem cotação, pelo custo) mais os investimentos pelo valor, sem a reserva | `GET /portfolio` (`net_worth`), Visão geral |
| Valor aplicado (custo) | O que foi pago pelo que ainda se tem, com as taxas | `Position.total_cost` |
| Resultado | Valor de mercado − custo das posições abertas | `domain/portfolio/valuation.py` (`unrealized_profit`) |
| Peso do ativo ("% dos reais" ou "% dos dólares") | Valor atual do ativo ÷ carteira inteira da moeda (bolsa, renda fixa e outros, sem a reserva). É a base do limite por ativo | `domain/portfolio/valuation.py` (`allocation_weights`) |
| Lucro nas vendas | Valor líquido da venda − custo baixado pelo preço médio | `SaleResult` (`realized_profit`) |
| Com proventos | Resultado + proventos recebidos do ativo | Posições, visão Resultado |
| Ganho total | Resultado das posições + lucro nas vendas + proventos recebidos | `gainSteps` (`lib/insights.ts`), "De onde veio o ganho" |
| Ganho da bolsa no mês / no período | Variação do valor de mercado, vendas e proventos, sem o dinheiro novo, a partir do primeiro fechamento | `GET /portfolio/returns` (`gain`) |
| Ganho com preço e vendas | O ganho do ano sem os proventos, que aparecem à parte | `lib/annual-report.ts` (`result`) |
| Rentabilidade | Ganho em %, ponderado no tempo (mês a mês, encadeado); "Minha carteira" (só a bolsa) ou com a renda fixa | `GET /portfolio/returns` (ADR 0015) |
| Dinheiro novo | Na bolsa, compras − vendas no período; o aporte do mês (abaixo do plano) soma a renda fixa | `contributed` da série de valor |
| Patrimônio líquido | Investimentos, reserva e contas − faturas em aberto; hoje a mercado, no mês a mês com a bolsa pelo custo | `NetWorthPoint`, `/patrimonio` |
| Média de proventos por mês | Proventos dos 12 meses fechados ÷ meses fechados desde o primeiro provento (no máximo 12) | `average_months` (`domain/income.py`) |
| Dividend yield (DY) | Proventos dos 12 meses fechados ÷ valor de hoje | `lib/income-yield.ts` |
| Yield on cost (YoC) | Proventos dos 12 meses fechados ÷ custo | `lib/income-yield.ts` |
| Valor patrimonial da cota (VP) | Patrimônio do fundo ÷ cotas, no informe mensal da CVM | `FundReport.book_value` |
| P/VP | Preço de hoje ÷ valor patrimonial da cota | `priceToBook` (`lib/fund-report.ts`) |
| Vacância | Área vaga ÷ área dos imóveis prontos para renda, no informe trimestral da CVM | `weighted_vacancy` (`domain/portfolio/fund_report.py`) |
| P/L | Preço ÷ lucro de 12 meses por ação (só a parte dos sócios da empresa) | `cvm_balances.py` e `lib/company-report.ts` |
| P/VP | Preço ÷ patrimônio por ação ou por cota | `lib/company-report.ts` e `lib/fund-report.ts` |
