# carteira.domain: regras de negócio puras

Coração do sistema. Código **sem I/O**: não acessa banco, rede, arquivo nem relógio do sistema; recebe dados e devolve resultados. Por isso é 100% testável com testes unitários e de propriedade.

| Item | Para que serve |
| --- | --- |
| `errors.py` | Hierarquia de erros de domínio: `DomainError` (base), `InvalidAmountError`, `CurrencyMismatchError`, `InvalidTransactionError`, `InsufficientPositionError` (atributos `ticker`, `requested`, `held`), `NoPositionError` (desdobro ou grupamento de ativo fora da carteira; atributos `ticker`, `event_date`) e `UnsupportedOperationError` (operação real que o domínio ainda não calcula; atributos `ticker`, `trade_date`). Mensagens em pt-BR e genéricas: sem PII e sem valores/quantidades (esses dados ficam nos atributos). |
| `money.py` | `Currency` (BRL, USD) e `Money(amount, currency)`: valor sempre `Decimal` finito (float, int e str são rejeitados); soma/subtração só na mesma moeda; multiplicação só por `Decimal`; `Money.zero(moeda)`. Moeda em texto (`USD`) é convertida para o enum; moeda desconhecida é rejeitada. `DOMAIN_DECIMAL_CONTEXT` (34 dígitos, arredondamento bancário, erro em divisão por zero e overflow) é o contexto de todas as contas do domínio, então o resultado não depende do contexto decimal de quem chama. |
| `ledger.py` | Lançamentos canônicos, a fonte da verdade: `Trade` (compra/venda com quantidade, preço unitário e custos da operação, validados; ticker normalizado; `side` em texto, vindo de banco/JSON, é convertido para `TradeSide`) e `Split` (desdobramento/grupamento como proporção **inteira** `from_quantity` → `to_quantity`, exata até em grupamentos 3:1, com efeito na data-ex). Datas são `date` entre 1970 e 2100 (`require_business_date`; barra "0026-10-15", ano digitado com 2 dígitos); um `datetime` é rejeitado. `normalize_ticker` exige código ASCII de 1 a 12 caracteres (letras, números, ponto ou hífen): espaço no meio, caractere invisível ou de largura total criariam ativos "fantasma". `CorporateEvent` (evento da B3 pela quantidade do extrato: desdobro soma as ações recebidas, grupamento define a nova quantidade, bonificação e subscrição somam ações ao `unit_cost` informado; sem custo informado, `cost_pending`). `LedgerEntry` = `Trade`, `Split` ou `CorporateEvent`. |
| `calendar.py` | `YearMonth` (mês de referência: `from_date`, `parse("AAAA-MM")`, `shift`, `next`, `previous`, `first_day`, `last_day`; ordenável) e `month_range(início, fim)` inclusivo. Mês nunca é string solta no domínio. |
| `income.py` | Proventos: `IncomeKind` (dividendo, JCP, rendimento, outro; `RECURRING_INCOME` são os três primeiros) e `IncomeEvent` (data de pagamento, ativo, tipo, valor **recebido** como informado, data com e quantidade opcionais; valida valor positivo e data com até o pagamento). Agregações: `income_by_month`, `income_by_ticker(desde)`, `income_summary(hoje)` (total, últimos 12 meses do calendário, média mensal, este mês e o anterior, por moeda) e `yield_on_cost`. Não calcula IR de JCP nem converte moeda. Recebido = pagamento até hoje; o futuro fica em `upcoming` (a receber). `income_outlook`: próximos 12 meses com o lançado (real), o estimado e o anunciado (data com por vir) separados; o esperado, por ativo ainda na carteira, é o maior entre a soma dos três e o mesmo mês do último ano. |
| `income_auto.py` | Proventos automáticos: `Announcement` (anúncio da B3 com valor bruto por ação, data com, pagamento e aprovação), `ticker_from_isin` (ON 3, PN 4, PNA 5, PNB 6, units e FIIs 11; recibos e direitos fora), `estimate` (bruto, IRRF do JCP pela maior alíquota entre aprovação e pagamento, sobre o bruto arredondado e líquido, a centavos HALF_EVEN; nada sem posição) e a porta `AnnouncementProvider`/`AnnouncementFetch`. `without_real`: cada real cobre o anúncio de valor estimado mais próximo. |
| `family.py` | Visão consolidada da família: `ClassAmount` e `sum_by_class` (soma por moeda e classe, sem câmbio; zero sai) e o teto de carteiras alheias por soma. |
| `income_check.py` | Conferência dos proventos lançados com os de um provedor: `ProviderDividend` (data-ex, valor por ação), `check_ticker` → `CheckItem` (`CheckStatus`: `missing`, `extra`, `different`). Esperado = valor por ação × quantidade na véspera da data-ex; pareamento pela data com (até 7 dias antes da data-ex) ou pelo pagamento (data-ex mais próxima antes, até 400 dias); tolerância de 2% (mínimo R$ 0,05). Só aponta; nunca altera. |
| `sharing.py` | Visão da família: limites (acessos e aberturas por dia) e `mask_email`, a forma curta do e-mail na auditoria. |
| `ticker_alias.py` | Troca de código (de-para, ADR 0013): `resolve` (o código de hoje, seguindo cadeias A → B → C), `check_alias` (recusa trocar pelo mesmo código, ciclos de qualquer tamanho, cadeias com mais de `MAX_CHAIN` trocas e papéis com mais de `MAX_GROUP` códigos), `equivalents` (todos os códigos do mesmo papel) e `code_groups` (o mesmo, para todos os códigos com troca de uma vez). |
| `finance/` | Finanças do dia a dia (ADR 0014): texto comparável das descrições, categorias padrão, regras de categoria e transferências sugeridas. Ver o README da pasta. |
| `holdings.py` | Investimentos acompanhados pelo valor (renda fixa, Tesouro, fundos, cripto, saldo em conta): `HoldingEntry` (aporte, resgate, saldo informado ou encerramento, que tira o valor que houver sem inventar rendimento), `summarize_holding` (aportes, resgates, valor atual, rendimento, data do último saldo, encerrado), `monthly_yield` (rendimento reconhecido por mês e % pelo método de Simple Dietz), `combine_monthly` (soma várias séries), `valuation_periods` (de um saldo informado ao seguinte, ou do primeiro aporte ou valor de partida, com rendimento e base por Modified Dietz; resgate sem capital conhecido e encerramento sem valor não geram período) e `ReserveGoal` + `months_covered` (meta da reserva de emergência em meses de custo). Resgate acima do valor vira rendimento; o primeiro saldo, sem nada antes, é o valor de partida (não é rendimento); resgate sem capital conhecido entra e sai sem rendimento e marca `incomplete`; o % do mês usa Modified Dietz (fluxos ponderados pelos dias; do resgate acima do valor só o principal); na soma de vários investimentos, a base do mês conta só os que tiveram saldo informado. O valor nunca fica negativo (hypothesis). `curve_basis`: o último saldo e os fluxos depois dele, para a curva (vazio se zerado). |
| `fixed_income.py` | Marcação na curva (ADR 0020): `Indexer` (prefixado % a.a., % do CDI, IPCA + % a.a., faixas validadas), `Assumptions` (CDI e IPCA anuais), `business_days` (252 por ano, feriados nacionais), `annualized_daily_pct`, `accumulated_pct`, `project` (cada fluxo levado à data; CDI publicado nos dias passados, premissa no resto; estimativa bruta, sem IR), `effective_annual_pct`; Tesouro: `TreasuryBond`, `treasury_bond_from_label`, `TreasuryPrice` (PU de resgate positivo), `treasury_value` (PU x quantidade, centavos) e a porta `TreasuryPriceProvider`. |
| `benchmark.py` | Comparação com o CDI: porta `RateProvider` (taxas diárias), `compound_pct(taxas, início, fim)` (CDI dos dias úteis d com início ≤ d < fim; sem cobertura completa, `None`) e `compare_periods(períodos, taxas, desde)` → `Comparison` (rendimento e CDI encadeados nos mesmos dias; `pct_of_benchmark`). Os períodos vêm de `holdings.valuation_periods` (de um saldo informado ao seguinte, Modified Dietz). |
| `brokerage.py` | Nota de corretagem (`BrokerageNote`; `withheld_retained` diz se o "Líquido para" confirma o IRRF impresso; `withholding_within_law` é o teto dele, 0,005% das vendas mais um centavo; `apportion_withholding` reparte o IRRF confirmado entre as vendas; casos irrf-006 e irrf-007): `apportion` reparte os custos pelo valor (caso `custos-001`) e `match_trades` casa cada linha com um lançamento salvo (data do pregão, ou da liquidação só em lançamento marcado como tal (`Known.settled`), tipo, quantidade, preço; ambíguo fica para a pessoa) e `earlier_picks` lembra, numa nota lida de novo, o lançamento que cada linha ambígua tinha. O casamento usa um índice por lado, quantidade e preço, recusa mais de mil lançamentos iguais num dia (`TooManyAlikeError`) e mostra até 50 candidatos por linha. |
| `market.py` | `Quote` (preço, variação do dia em %, horário) e a porta `QuoteProvider` (ticker → moeda da posição; devolve só as cotações obtidas, nunca lança por um ativo). Porta `MarketIndicatorProvider` (`get_symbols`: símbolo do provedor → moeda esperada, vindo de uma lista fixa do servidor; devolve as cotações obtidas chaveadas pelo símbolo pedido, nunca lança). Também a porta `UsdRateProvider` (PTAX de venda por dia). `DividendHistoryProvider`: proventos por ação (data-ex, valor da época, sem ajuste de desdobramento) por ticker e período; `None` = falha; nunca lança. |
| `portfolio` | Carteira derivada do ledger: posições abertas, preço médio e resultados realizados (ver [portfolio/README.md](portfolio/README.md)). |
| `tax` | Motor fiscal: regras versionadas com fonte, apuração mensal de renda variável, DARF, dias úteis e códigos do IRPF (ver [tax/README.md](tax/README.md)). |
| `net_worth.py` | Patrimônio total no fim de cada mês: ações e fundos pelo custo, investimentos por valor no fim do mês, contas (saldo inicial mais lançamentos) e cartões (dívida negativa; toda compra conta, o saldo inicial é só a dívida de fora). |
| `lending.py` | Aluguel de ações: o que segue emprestado (liquidação mais recente de cada contrato) e o rendimento por ano de quem emprestou. Não entra no IR. |

## Exemplo

```python
from datetime import date
from decimal import Decimal
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import build_portfolio

brl = lambda v: Money(Decimal(v), Currency.BRL)
state = build_portfolio(
    [
        Trade(date(2026, 3, 2), "PETR4", TradeSide.BUY, Decimal("100"), brl("10.00"), brl("10.00")),
        Trade(date(2026, 3, 3), "PETR4", TradeSide.SELL, Decimal("40"), brl("15.00"), brl("4.00")),
    ]
)
state.positions["PETR4"].average_cost  # R$ 10,10 (custos entram no preço médio)
state.realized[0].profit  # R$ 192,00 (596,00 líquido − 404,00 de custo)
```

## Ainda não coberto (próximas etapas)

- Amortização e incorporação; o custo de bonificação e subscrição vem da pessoa (o extrato da B3 não traz).
- Day trade: compra e venda do mesmo ticker no mesmo dia são **recusadas** (`UnsupportedOperationError`) até existir a separação de day trade (o preço médio do swing trade exclui essas operações).
- Cadastro global de ativos (`Asset`: setor, CNPJ, tipo para regras fiscais). A classe de alocação já existe (`portfolio/classes.py`).

> Os custos da operação entram no preço médio, convenção das plataformas e base do cálculo de IR. A regra foi validada (Perguntão IRPF 2026, pergunta 708; IN RFB 1.585/2015, art. 56, § 3º) e o motor fiscal usa `SaleResult.profit` (ver `tax/`).

Regras de código: `.claude/rules/python.md` e `.claude/rules/money-and-dates.md`.
