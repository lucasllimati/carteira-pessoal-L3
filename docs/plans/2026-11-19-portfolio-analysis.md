# Análise da carteira: histórico de valor de mercado, rankings, oportunidades e recomendação de compra

> **Para agentes:** execute com `superpowers:executing-plans` (TDD, commits pequenos). Passos em checkbox.

**Objetivo:** uma tela **Análise** para decidir o próximo aporte, com:

- evolução do valor aplicado × valor de mercado (e proventos) com filtros;
- rankings;
- preço de hoje × preço médio e × preço teto;
- recomendação de compra para rebalancear.

**Arquitetura:**

- **Histórico de preços:** só os preços de **fechamento públicos** de cada ativo por dia, numa tabela global **sem dado pessoal** (como o CDI, ADR 0005).
- **Valor da carteira em cada data:** recalculado na hora, a partir do ledger salvo. Nenhum valor da pessoa é gravado de novo.
- **Rankings, oportunidades e recomendação:** saem dos números que `/portfolio` já devolve (PR #29), mais o "preço × preço médio".

**Tecnologias:**

- API: FastAPI, SQLAlchemy 2.1, Alembic (migração 0006), Postgres, `httpx`, pytest/hypothesis.
- Web: Next 16, gráficos próprios em `components/charts` (skill `dataviz`) e Vitest.

## Desenho aprovado (conversa de 2026-11-19)

- **Pedido:**
  - mais gráficos, dinâmicos e com filtros (aplicado, mercado, proventos);
  - rankings: mais investidas, maior aplicado, maior valor de mercado, maior prejuízo, maiores quedas do dia, mais proventos;
  - preço atual × preço médio e × preço teto, "para facilitar o que investir da próxima vez";
  - recomendação de compra para rebalancear;
  - **salvar o histórico do valor da carteira de forma segura e difícil de vazar**.
- **Abordagens consideradas:**
  1. **Cotações públicas + recálculo (escolhida).** Não cria dado pessoal novo, e o histórico vem desde a primeira compra.
  2. Foto diária cifrada por pessoa. Descartada: histórico só daqui para frente, precisa de agendador (não há) e torna gráficos e somas lentos.
  3. Foto diária em claro. Descartada: grava valores da pessoa abertos.
- **Metas × real e plano de aporte** já existem (PR #29). A tela nova reaproveita isso: a recomendação usa `target_gap` e `ceiling_gap_pct`, e "Planejar aporte" continua na alocação por classe.

## Decisões (padrões, reversíveis)

1. **Tabelas novas (migração 0006), globais, sem `user_id`** (regra sql.md: referência pública):
   - `price_history`: `(ticker, currency, price_date)` como PK, `close NUMERIC(20,8)` > 0. Só dias passados e fechados.
   - `price_coverage`: `(ticker, currency)` como PK, com `covered_from` e `covered_until`. Guarda o intervalo já pedido ao provedor, para não repetir o pedido de um buraco (ativo sem negociação, código trocado) nem de fim de semana.
   - Residual: a tabela mostra que _alguém_ da família consultou um ativo, sem quantidade nem valor. Vai para o threat model.
2. **Busca no Yahoo** (endpoint de gráfico, `interval=1d`, `events=split`):
   - Só com o opt-in de cotações (`?quotes=true` + header anti-CSRF). Só os códigos saem do computador.
   - O "close" do Yahoo já vem **ajustado por desdobramento**, e o ledger guarda as quantidades da época. Por isso o adaptador **desfaz o ajuste**: multiplica os fechamentos anteriores a cada desdobramento/grupamento pela proporção dele.
   - Mesmos limites das cotações: resposta até 1 MB, `Decimal`, preço em [10^-8, 10^9) com 8 casas, prazo total e até 100 tickers.
   - Falha não grava a cobertura. Resposta válida, mesmo vazia, grava.
3. **Série de valor:** um ponto no **fim de cada mês** desde o primeiro lançamento e um ponto **hoje**.
   - Hoje usa a cotação ao vivo, se houver; senão, o último fechamento.
   - Em cada ponto, por moeda:
     - aplicado (custo das posições abertas);
     - valor de mercado (quantidade × último fechamento até a data, aceitando até 10 dias corridos para trás; sem preço, a posição entra pelo custo e conta em `without_price`);
     - proventos recebidos acumulados até a data.
   - **Filtro por classe:** usa a classe atual de cada ativo (escolha da pessoa ou sugestão).
   - Os investimentos acompanhados pelo valor (renda fixa e outros) ficam fora desta série ("na bolsa"). Eles já têm o histórico próprio deles.
4. **Preço × preço médio:** `price_vs_average_pct = (cotação − PM) ÷ PM × 100`, por posição, só com cotação e PM > 0. Negativo = abaixo do PM.
5. **Oportunidades** (web, a partir de `/portfolio`):
   - "abaixo do PM" quando `price_vs_average_pct ≤ 0`;
   - "perto do PM" quando fica entre 0 e +5%;
   - "abaixo do teto" quando `ceiling_gap_pct ≥ 0`.
   - Ordem: abaixo do teto primeiro, depois a menor distância do PM.
6. **Recomendação de compra** (web): ativos com meta e **faltando** dinheiro (`target_gap > 0`), sem passar do teto.
   - Ordenados pelo que falta em R$, com selos "abaixo do PM" e "abaixo do teto".
   - Link para "Planejar aporte", que divide um valor.
7. **Rankings** (web, top 5, escolhidos por abas):
   - peso na carteira ("mais investidas");
   - valor aplicado;
   - valor de mercado (ou custo);
   - maior prejuízo (`unrealized_profit`, os mais negativos);
   - maiores quedas do dia (`day_change_pct`, os mais negativos);
   - mais proventos (`income_received`).
   - A ordem compara strings decimais exatas (`compareDecimal`), sem float.
8. **Tela `/analise`** ("Análise"), no menu lateral e em "Mais":
   - filtros de moeda e classe, e de período no gráfico (12 meses, 5 anos, tudo);
   - cartões com aplicado, mercado e resultado com proventos;
   - evolução (área de mercado com a linha do aplicado);
   - oportunidades (barras divergentes do % até o PM, com o teto marcado);
   - rankings;
   - recomendação.
   - Sem cotações, a tela explica e oferece ligar.
9. **ADR 0006:** histórico de valor por cotações públicas e recálculo, sem guardar fotos dos valores da pessoa.

## Restrições globais

- Dinheiro só `Decimal`/`NUMERIC` com moeda, strings decimais na API. Na web, nada de conta com `number` sobre valor persistido; ordenação por comparação exata.
- Toda leitura de dado de usuário por `user_id` da sessão; endpoint novo com teste de isolamento.
- Dados a terceiros só com opt-in (cotações), apenas o ticker. Dado histórico fechado não é rebuscado (pipelines.md).
- Testes sintéticos, sem rede (provedor falso). TDD no domínio.
- Documentação viva: README de cada pasta tocada, dicionário de dados, threat model, ADR.

## Pontos de atenção da revisão

1. **Desdobramento no meio do histórico:** o valor de mercado antes da data do desdobramento não pode cair pela metade. Coberto por teste no adaptador e no domínio.
2. **Ativo sem preço num mês** (código trocado, sem negócio): entra pelo custo e conta em `without_price`, sem derrubar a série.
3. **Primeiro acesso com muitos ativos:** o prazo total corta a busca. O que veio é gravado e o resto vem na próxima visita (cobertura parcial), sem erro.
4. **Venda total e recompra:** os meses sem posição valem 0 naquele ativo.
5. **Filtro de classe sem ativos:** série vazia, com mensagem "Nada no período", sem erro.

---

## Depois da revisão

- **Série de cada ativo desde 2000, igual para todos.** Depois, só o fim que falta. O cache não guarda quando alguém comprou, e não há pedido do começo, onde desdobramentos posteriores deixariam o ajuste pela metade. Todo pedido traz os eventos até hoje.
- **Sem o opt-in de cotações, a série não lê o cache** e vale o custo.
- **Limites:** 300 meses e 300 ativos; leitura só perto dos pontos; bisseção.
- **Busca no provedor:** executor próprio para o histórico, falha guardada 15 minutos, barras antes de 2000 puladas, e o preço de ativo vendido só até a venda.
- **Limitação:** a data do crédito do desdobramento no extrato da B3 vem depois da data-ex (ADR 0006).

### Tarefa 1: domínio (preço × PM e série de valor)

**Arquivos:**

- `apps/api/src/carteira/domain/portfolio/metrics.py`: `price_vs_average_pct(price: Money, average_cost: Money) -> Decimal | None`.
- Criar `apps/api/src/carteira/domain/portfolio/value_history.py`.
- Testes: `apps/api/tests/domain/test_metrics.py` e `test_value_history.py`.

**Interfaces produzidas:**

- `ValuePoint(point_date: date, currency: Currency, invested: Money, market_value: Money, income: Money, without_price: int)`.
- `type Closes = Mapping[str, Mapping[date, Decimal]]`: ticker → dia → fechamento.
- `value_series(entries: Iterable[LedgerEntry], closes: Closes, points: Sequence[date], *, include: Callable[[str], bool] = lambda _: True, income: Iterable[IncomeEvent] = (), live: Mapping[str, Money] | None = None) -> list[ValuePoint]`. `live` vale só no último ponto.
- `month_end_points(first: date, today: date) -> list[date]`: fins de mês de `first` até o mês anterior a `today`, e depois `today`.

**Passos:**

- [ ] Testes:
  - `price_vs_average_pct(brl("9"), brl("10")) == -10`; PM zero → `None`; moedas diferentes → `None`.
  - Série com compra em jan e venda parcial em mar: aplicado e mercado nos fins de mês.
  - Fechamento 10 dias antes vale e 11 não (entra pelo custo, `without_price=1`).
  - Desdobro 2:1 em fev com preços desajustados: o valor não cai.
  - Proventos acumulados por data e moeda.
  - `include` filtra os ativos.
  - Venda total zera e a recompra volta.
  - `live` usado só no último ponto.
- [ ] Implementar com uma passada pelo ledger (`replay`) e uma foto das posições em cada ponto.
- [ ] Commit `feat(domain): ...`.

### Tarefa 2: adaptador (histórico do Yahoo)

**Arquivos:**

- `apps/api/src/carteira/domain/market.py`: porta `PriceHistoryProvider.daily_closes(requests: Mapping[str, tuple[Currency, date, date]]) -> dict[str, dict[date, Decimal] | None]`. `None` = falhou e não grava cobertura.
- `apps/api/src/carteira/adapters/market_data/yahoo.py`: `YahooQuoteProvider.daily_closes`, com `period1`/`period2` em UTC, `interval=1d` e `events=split`.
- Teste: `tests/adapters/market_data/test_yahoo.py`.

**Passos:**

- [ ] Testes:
  - Parse dos fechamentos por data no fuso da bolsa (`gmtoffset` do meta).
  - `null` no meio é ignorado.
  - Desdobramento 2:1 dobra os anteriores; grupamento 1:10 divide.
  - Resposta grande, hostil ou com preço fora da faixa → `None`.
  - Até 100 tickers e prazo total.
- [ ] Implementar reaproveitando `_download` (parâmetros por chamada) e o executor.
- [ ] Commit `feat(market-data): ...`.

### Tarefa 3: dados e cache (migração 0006)

**Arquivos:**

- Modelos `PriceHistoryRow` e `PriceCoverageRow`.
- Migração `20261119_0006_create_price_history.py`.
- `PriceHistoryRepository.closes(ticker, currency, start, end)`, `coverage(...)`, `save(...)` (upsert, `ON CONFLICT DO NOTHING`) e `extend_coverage(...)`.
- `application/price_history.py`: `closes_for(repo, provider | None, wanted: Mapping[str, tuple[Currency, date]], today: date) -> dict[str, dict[date, Decimal]]`.
  - Pede ao provedor só o que falta na cobertura, até ontem.
  - Grava os preços e a cobertura numa transação.
- Testes: `tests/application/test_price_history_cache.py` e o de migrações.

**Passos:**

- [ ] Testes:
  - Primeira busca grava preços e cobertura; a segunda não chama o provedor.
  - Só o que falta, na frente e atrás.
  - Nunca hoje.
  - Falha não grava cobertura.
  - Sem provedor (sem opt-in), só o cache.
- [ ] Implementar e atualizar o dicionário de dados.
- [ ] Commit `feat(data): ...`.

### Tarefa 4: API

**Arquivos:**

- `api/routes/portfolio.py`: `PositionOut.price_vs_average_pct`.
- `api/routes/ledger.py`: `GET /portfolio/value-history?currency=BRL&asset_class=...&quotes=true`, com resposta `ValueHistoryOut`:
  - `currency`;
  - `points: [{date, invested, market_value, income, without_price}]`;
  - `quotes_requested`.
  - Com `quotes=true` exige o header anti-CSRF.
- `api/deps.py`: `get_history_provider`, substituível nos testes.
- Teste: `tests/api/test_value_history_routes.py`.

**Passos:**

- [ ] Testes:
  - Série com histórico falso.
  - Filtro de classe e moeda.
  - Sem `quotes` não chama o provedor.
  - `quotes=true` sem header = 403.
  - **Isolamento:** a Bia não vê a série da Ana, e a série dela vem vazia.
  - Login obrigatório.
  - `price_vs_average_pct` em `/portfolio`.
- [ ] Commit `feat(api): ...`.

### Tarefa 5: web

**Arquivos:**

- `lib/analysis.ts` (+ teste): `compareDecimal`, `rankings(positions, kind, limit=5)`, `opportunities(positions)` e `buyRecommendations(positions)`.
- `lib/api.ts`: `getValueHistory`.
- `components/charts/line-area-chart.tsx` (duas séries: área do mercado e linha do aplicado) e `components/charts/diverging-bars.tsx`.
- `app/analise/page.tsx` e `analysis-view.tsx`.
- Menu: `app-shell.tsx` e `app/mais`.

**Passos:**

- [ ] Testes Vitest de `lib/analysis.ts`: ordem exata com decimais, empates por ticker, prejuízo só negativos, quedas só com variação, classificação das oportunidades e recomendação sem os acima do teto.
- [ ] Tela com estados de carregando, vazio e erro, "Ocultar valores" e 360 px.
- [ ] QA com Playwright + axe na demonstração, com carteira fictícia.
- [ ] Commit `feat(web): ...`.

### Tarefa 6: documentação, revisão e PR

- [ ] ADR 0006, threat model (tabelas globais de preço e residual), READMEs e `docs/fluxos.md`.
- [ ] `code-reviewer` + `security-auditor` + `/security-check`, corrigir e registrar.
- [ ] PR para a `main`.
