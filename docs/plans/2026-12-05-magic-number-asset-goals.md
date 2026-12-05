# Número mágico e metas por ativo: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (execução na própria sessão), com TDD.

**Goal:** mostrar, por ativo, quantas unidades são precisas para o rendimento comprar mais uma, e acompanhar metas por quantidade ou por valor, em etapas.

**Architecture:** cálculo puro em `domain/portfolio/` (derivado do ledger e dos proventos recebidos; nada é gravado). Só as metas são gravadas: tabela `asset_goals`, uma linha por etapa, por carteira. Uma rota de leitura monta o relatório e uma de escrita troca as metas de um ou vários ativos.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic (migração `0032`), Next 16, componentes de gráfico próprios.

## Requisitos confirmados com o dono (05/12/2026)

- Número mágico = ⌈preço ÷ rendimento por unidade⌉.
- Base **padrão**, para ações e FIIs: soma dos rendimentos por unidade pagos desde 1º de janeiro do ano atual ÷ número do mês atual.
- Outras bases: último pagamento e média de 12 meses.
- Histórico mês a mês desde janeiro do ano atual.
- Mostrar quanto falta em unidades e em reais ao preço atual.
- Metas por ativo por **quantidade** (50, 150, 1000) ou por **valor** (5 mil, 20 mil), em etapas (5 mil → 10 mil: a próxima vale quando a anterior é alcançada), aplicáveis a vários ativos de uma vez e ajustáveis um a um. O progresso é derivado do ledger e das cotações.

## Decisões minhas (a pessoa pode corrigir)

- Meta por valor compara com o **valor de mercado**; sem cotação, com o preço médio, avisando na tela.
- Rendimento = dividendos, JCP e rendimentos já pagos (o tipo `outro` fica de fora, como na sugestão Bazin).
- Último pagamento com mais de 12 meses não conta (ativo que parou de pagar).
- Mês sem pagamento entra na média (o divisor é o número do mês), e a tela diz em quantos meses houve pagamento.
- O histórico mês a mês usa o preço de hoje (isola a mudança do rendimento) e a quantidade do fim de cada mês.

## Global Constraints

- Dinheiro e quantidade em `Decimal`/`NUMERIC` com moeda; a web não faz conta com `number` (só para desenhar).
- `user_id` vem da sessão; ativo que não é da pessoa = 404; teste de isolamento em cada rota nova.
- Cotações só com opt-in (`quotes=true`); sem opt-in nada sai da máquina.
- UI em pt-BR, código em inglês; documentação no mesmo commit.

## Review Focus

- Divisão não exata (1 ÷ 12) não pode empurrar o número mágico uma unidade para cima.
- Ativo sem provento, sem cotação ou já zerado não quebra a tela: mostra "sem dados" e segue.
- Ativos de moedas diferentes numa meta por valor em lote: recusado com mensagem.
- Excluir ou desfazer a importação que criou o ativo leva as metas junto; trocar o código (de-para) leva as metas para o código novo.
- Carteira 2 não vê nem altera metas da carteira principal.

---

### Task 1: cálculo do número mágico (domínio)

**Files:** Create `apps/api/src/carteira/domain/portfolio/magic.py`; Test `apps/api/tests/domain/test_magic.py`.

**Interfaces (Produces):**

- `magic_number(price: Decimal, income: Decimal, periods: int = 1) -> int | None`: ⌈price × periods ÷ income⌉; `None` com preço ou rendimento ≤ 0 ou acima de `MAX_MAGIC = 10**12`.
- `IncomeBase(total: Decimal, periods: int)` com `per_period -> Decimal`.
- `income_bases(events: Iterable[IncomeEvent], *, today: date, quantity_now: Decimal) -> IncomeBases` com `year_average: IncomeBase | None` (periods = `today.month`), `twelve_months: IncomeBase | None` (periods = 12), `last_payment: IncomeBase | None` (periods = 1), `last_paid_on: date | None`, `months_paid: int`.
- `monthly_income(events, *, today, quantity_now) -> list[MonthIncome]` com `month: date` (dia 1º, de janeiro ao mês atual), `per_unit: Decimal`, `year_to_date: Decimal`.

- [ ] Testes: média do ano ÷ mês; 1,00 ÷ 12 com preço 1,00 dá 12 (não 13); último pagamento soma linhas da mesma data; pagamento futuro e `outro` fora; sem pagamento no ano → `None`; quantidade faltando usa a atual; mensal preenche meses vazios com zero.
- [ ] Implementar reaproveitando `dividends_per_share`; commit `feat(portfolio): compute the magic number per asset`.

### Task 2: metas por ativo (domínio)

**Files:** Create `apps/api/src/carteira/domain/portfolio/asset_goals.py`; Test `apps/api/tests/domain/test_asset_goals.py`.

**Interfaces (Produces):**

- `GoalKind` (`quantity`, `value`), `MAX_STEPS = 10`.
- `validate_steps(kind: GoalKind, steps: Sequence[Decimal]) -> tuple[Decimal, ...]`: 1 a 10 etapas, positivas, crescentes, `< 10**15`; quantidade até 10 casas, valor até 2. Erro `InvalidGoalError(DomainError)`.
- `goal_progress(kind, steps, *, quantity: Decimal, price: Money | None) -> GoalProgress` com `steps: tuple[GoalStep(target, reached)]`, `current: Decimal | None`, `active: Decimal | None`, `progress_pct: Decimal | None`, `missing: Decimal | None` (na unidade da meta), `missing_quantity: Decimal | None` (valor: ⌈falta ÷ preço⌉), `missing_cost: Money | None`, `done: bool`.

- [ ] Testes: etapa ativa é a primeira não alcançada; todas alcançadas → `done`; valor sem preço → sem progresso; quantidade sem preço → progresso sem custo; etapas fora de ordem, repetidas, zero ou 11 → erro.
- [ ] Commit `feat(portfolio): track per-asset goals in steps`.

### Task 3: tabela, repositório, limpeza e exportação

**Files:** Modify `adapters/persistence/models.py`, `adapters/persistence/repositories.py`, `application/asset_settings.py` (`forget_orphans`), `application/account.py` (`EXPORT_VERSION = 24`, chave `asset_goals`), `api/routes/account.py`, `api/deps.py`, `adapters/postgres_backup.py`; Create migração `apps/api/migrations/versions/20261205_0032_asset_goals.py`; Tests `tests/adapters/persistence/test_asset_goals_repository.py`, `test_migrations.py`, testes que fixam a versão da exportação.

**Interfaces (Produces):**

- `AssetGoalRow` (`asset_goals`): PK `(portfolio_id, ticker, target)`; `user_id`, `currency`, `kind`, `target NUMERIC(28,10) > 0`; FK composta `(user_id, portfolio_id)` em cascata; índice `(user_id, portfolio_id)`.
- `AssetGoalRepository(_PortfolioScoped)`: `list_rows(user_id)`, `replace(user_id, ticker, *, currency, kind, steps)` (vazio apaga).
- `LedgerRepository.drop_orphan_asset_goals(user_id) -> list[str]`; `TickerAliasRepository._merge_asset_goals(user_id, old, new)` (por carteira, as do código novo valem).

- [ ] Testes: isolamento por pessoa e carteira; troca atômica; órfãs saem; de-para; upgrade/downgrade.
- [ ] Commit `feat(db): store per-asset goals`.

### Task 4: casos de uso e rotas

**Files:** Create `application/magic_number.py`, `api/routes/magic_number.py`; Modify `api/main.py`; Test `tests/api/test_magic_number_routes.py`.

**Interfaces (Produces):**

- `GET /portfolio/magic-number?quotes=` (header anti-CSRF) → `{quotes_requested, month: "AAAA-MM", assets: [...]}`; cada ativo: `ticker, currency, asset_class, quantity, price|null, price_source: "quote"|"average_cost"|null, months_paid, last_paid_on|null, bases: {year_average, twelve_months, last_payment: {income_per_unit, magic_number, missing_quantity, missing_cost, income, progress_pct} | null}, months: [{month, income_per_unit, average_per_unit, magic_number, quantity}], goal: {...} | null`. Entram posições abertas e ativos com meta.
- `PUT /portfolio/asset-goals` `{tickers: 1..200, kind, steps: 0..10}` → 204; etapas vazias apagam. 404 se algum ticker nunca foi negociado pela pessoa nesta carteira; 422 para etapas inválidas ou meta por valor com moedas misturadas. Auditoria `asset.goals_set` sem valores.

- [ ] Testes: média do ano; sem cotação usa preço médio; com cotação falsa; lote; apagar; 404 de ativo alheio e de outra carteira; 403 sem header; 401 sem sessão.
- [ ] Commit `feat(api): serve the magic number and per-asset goals`.

### Task 5: tela

**Files:** Create `apps/web/src/app/metas/{page.tsx,magic-view.tsx,goal-form.tsx,month-detail.tsx,README.md}`, `apps/web/src/lib/magic.ts` (+ teste); Modify `lib/api.ts`, `components/app-shell.tsx`, `app/mais/page.tsx`, `components/charts/column-chart.tsx` (marca pela `kind`, não pela posição 2).

- [ ] Base selecionável (padrão média do ano), filtro por classe e moeda, resumo, tabela/cartões com progresso, seleção em lote, formulário de etapas, detalhe mês a mês (quantidade × número mágico; rendimento × média), aviso sem cotações, carregando/vazio/erro, ocultar valores, 360 px.
- [ ] Commit `feat(web): add the magic number and goals screen`.

### Task 6: verificação e PR

- [ ] Docs (READMEs, `fluxos.md`, `modelo-de-dados.md`, `glossario.md`, threat model).
- [ ] Suíte inteira, lint, tipos; QA no navegador (1366 e 390 px, axe); `/security-check` + `security-auditor`.
- [ ] PR empilhado sobre #136 (mesclar #135 e #136 antes).
