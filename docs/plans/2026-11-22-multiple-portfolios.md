# Várias carteiras por pessoa: plano de implementação

> **Para agentes:** sub-skill obrigatória: `superpowers:executing-plans` (ou `superpowers:subagent-driven-development`). Os passos usam checkbox (`- [ ]`).

**Objetivo:** cada pessoa tem N carteiras (como no Investidor10). Uma é a **principal**, a única com imposto de renda; as outras são de acompanhamento (valor, preço teto, simulação).

**Arquitetura:**

- **Repositório amarrado à carteira.** A dependência `current_portfolio` lê o header `X-Carteira-Portfolio`, confere que a carteira é da pessoa da sessão (senão 404) e devolve o id. Os repositórios de dados por carteira nascem com esse id e filtram por ele além do `user_id`. Os casos de uso (`application/`) não mudam de assinatura.
- **Integridade no banco.** FK composta `(user_id, portfolio_id) → portfolios(user_id, id)`: uma linha nunca aponta para a carteira de outra pessoa.

**Stack:** FastAPI, SQLAlchemy 2.1, Alembic, Postgres (testcontainers), Next 16, Vitest, Playwright.

**Base:** `feat/multiple-portfolios`, a partir do `main` com o PR #39 (migração 0009). Migrações: 0010 (expandir e preencher) e 0011 (contrair), conforme a skill `migration`.

## Desenho (o que foi decidido)

Pedido do dono, em 21/11: "quero fazer tipo o que tem na investor10, lá após logar você pode fazer N carteiras. [...] O IR [...] deve ser feito somente na carteira principal, talvez criar uma flag que só pode estar atrelada a uma carteira por usuário, as outras seriam mais simplificadas, só para acompanhar o valor, alerta, simulação".

**Por carteira:**

- importações (`imports`);
- lançamentos (`trades`);
- proventos (`income_events`);
- eventos corporativos (`corporate_events`);
- renda fixa e outros (`holdings`, `holding_entries`);
- metas por classe (`allocation_targets`);
- preço teto e metas por ativo (`user_asset_settings`).

**Por pessoa:**

- classe de cada ativo (`user_asset_classes`);
- lista de acompanhamento (`watchlist_items`);
- meta da reserva (`reserve_goals`);
- prejuízo inicial do IR (`tax_opening_losses`);
- auditoria, sessões e 2FA.

**Carteira principal:**

- Uma por pessoa: índice único parcial `uq_portfolios__user_id_main` em `(user_id) WHERE is_main`.
- O cadastro cria a "Carteira principal".
- A migração cria uma principal para cada pessoa existente e põe todo o histórico nela.

**Imposto e reserva:**

- `/tax/*` e `/reserve` usam **sempre a principal**, seja qual for a carteira ativa.
- A tela de Imposto diz isso.
- A reserva é dinheiro real da pessoa, por isso fica na principal; a meta da reserva é por pessoa.

**Carteira ativa:**

- A web guarda o id em `localStorage` (preferência de interface: só um id, sem dado sensível) e manda `X-Carteira-Portfolio` em todo pedido.
- Sem o header, vale a principal.
- Carteira de outra pessoa ou inexistente: 404.
- Na web, um 404 da carteira ativa volta para a principal.

**Rotas novas (`/portfolios`):**

- `GET /portfolios`: lista com `id`, `name`, `is_main`, `assets` (tickers distintos com lançamento ou evento) e `created_at`.
- `POST /portfolios {name}`.
- `PATCH /portfolios/{id} {name}`.
- `POST /portfolios/{id}/main`: troca a principal; o IR passa a ser calculado nela.
- `DELETE /portfolios/{id}`: apaga a carteira e tudo dela, em cascata. A principal não pode ser apagada (409).

**Limites:**

- Até 10 carteiras por pessoa.
- Nome com 1 a 60 caracteres, sem caracteres de controle e com a mesma recusa de número de conta (`looks_like_account`).
- Os tetos atuais (50 mil lançamentos etc.) continuam valendo **por pessoa**, somando as carteiras (decidido na revisão de segurança: por carteira, a exportação ficaria até 10 vezes maior).

**Exportação v8:** `portfolios` (lista) e `portfolio_id` em cada linha de dado por carteira.

**Escolhas minhas (o dono pode corrigir):**

- Sem visão consolidada de todas as carteiras nesta entrega.
- O seletor mostra o nº de ativos, não o resultado: o resultado exige cotações por carteira, e isso fica para o polimento.
- Trocar a principal pede confirmação na tela, porque muda o IR.

**Fora do escopo (anti-objetivos):**

- Compartilhar carteira entre pessoas.
- Mover lançamentos de uma carteira para outra.
- IR em carteira de acompanhamento.

## Restrições globais

- Dinheiro `Decimal`/`NUMERIC`; nada muda nos tipos.
- `user_id` só da sessão; o id da carteira vem do header, mas só vale depois de conferido contra a sessão (404 se não for da pessoa).
- Toda rota nova com teste de isolamento (B recebe 404 na carteira de A).
- Importações idempotentes **por carteira**: o mesmo arquivo em duas carteiras é aceito; duas vezes na mesma carteira, não.
- Migração reversível, com o backfill no `upgrade` e o `downgrade` funcional (só com uma carteira por pessoa).
- Documentação viva no mesmo commit: README da pasta, `modelo-de-dados.md`, threat model, fluxos, ADR 0009.

## Foco da revisão

1. **Header ausente ou lixo** (`X-Carteira-Portfolio: abc`): sem header vale a principal; formato inválido dá 404, nunca 422 com stack nem 500.
2. **Apagar a carteira ativa noutra aba:** o próximo pedido dá 404 e a web volta para a principal sem perder a sessão.
3. **Trocar a principal com DARF já calculado:** a tela de Imposto recarrega e passa a mostrar a nova principal (nada fica guardado).
4. **Importar o mesmo extrato em duas carteiras:** as duas aceitam; desfazer numa não toca na outra.
5. **Classe do ativo é por pessoa:** mudar a classe na carteira 2 muda também na principal, e a tela avisa ("vale para todas as suas carteiras").

---

### Task 1: Tabela `portfolios`, coluna `portfolio_id` e migração 0010

**Arquivos:**

- Modificar: `apps/api/src/carteira/adapters/persistence/models.py`
- Criar: `apps/api/migrations/versions/20261122_0010_portfolios.py`
- Teste: `apps/api/tests/adapters/persistence/test_migrations.py`

**Interfaces produzidas:**

- `PortfolioRow(id, user_id, name, is_main, created_at, updated_at)`, tabela `portfolios`, com `UniqueConstraint("user_id", "id")` (alvo da FK composta).
- Índice único parcial `uq_portfolios__user_id_main` em `(user_id) WHERE is_main`.
- `portfolio_id: Mapped[uuid.UUID]` em `ImportRow`, `TradeRow`, `IncomeEventRow`, `CorporateEventRow`, `HoldingRow`, `HoldingEntryRow`, `AllocationTargetRow` e `AssetSettingsRow`. Cada um tem `ForeignKeyConstraint(["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE")`.
- Únicos trocados:
  - `uq_trades__portfolio_id_dedupe_key`, e o mesmo em `income_events`, `corporate_events` e `holding_entries`;
  - `uq_imports__portfolio_id_file_sha256`;
  - `uq_holdings__portfolio_id_source_ref`.
- PKs trocadas: `user_asset_settings (portfolio_id, ticker)` e `allocation_targets (portfolio_id, currency, asset_class)`.
- Índices `(portfolio_id, trade_date)`, `(portfolio_id, ticker)`, `(portfolio_id, pay_date)`, `(portfolio_id, event_date)`.

- [ ] **Passo 1: teste da migração que falha**
  - `test_migration_moves_history_into_the_main_portfolio`: cria duas pessoas com lançamentos na 0009, roda `upgrade head` e confere:
    - uma carteira `is_main` por pessoa, de nome "Carteira principal";
    - todo `trades.portfolio_id` igual à principal do dono;
    - `downgrade 0009` devolve as tabelas sem a coluna.
  - `test_two_main_portfolios_are_refused`: inserir uma segunda `is_main=true` da mesma pessoa levanta `IntegrityError`.
  - `TABLES` inclui `portfolios`.
- [ ] **Passo 2:** `uv run pytest apps/api/tests/adapters/persistence/test_migrations.py`. Deve **falhar**.
- [ ] **Passo 3:** modelos e migração.
  - `upgrade`:
    1. cria `portfolios`;
    2. `INSERT INTO portfolios (id, user_id, name, is_main) SELECT gen_random_uuid(), id, 'Carteira principal', true FROM users`;
    3. em cada tabela, `ADD COLUMN portfolio_id UUID` nulo, `UPDATE ... SET portfolio_id = p.id FROM portfolios p WHERE p.user_id = t.user_id AND p.is_main`, e depois `SET NOT NULL`;
    4. FK composta, troca dos únicos, PKs e índices.
  - `downgrade`: recusa (`RuntimeError`) se alguma pessoa tiver mais de uma carteira. Senão desfaz na ordem inversa.
- [ ] **Passo 4:** o mesmo comando deve **passar**. Rodar também `uv run pytest -q`: os repositórios ainda não gravam `portfolio_id`, então os inserts falham. Por isso a Task 2 entra no mesmo commit.
- [ ] **Passo 5:** atualizar `migrations/versions/README.md`, `docs/architecture/modelo-de-dados.md` (tabela `portfolios`, coluna nova, ER) e `adapters/persistence/README.md`.

### Task 2: Repositórios amarrados à carteira

**Arquivos:**

- Modificar: `apps/api/src/carteira/adapters/persistence/repositories.py`
- Criar: `apps/api/src/carteira/adapters/persistence/portfolios.py` (`PortfolioRepository`)
- Teste: `apps/api/tests/adapters/persistence/test_portfolio_scope.py`

**Interfaces:**

- **Consome:** a Task 1.
- **Produz:**
  - `LedgerRepository`, `IncomeRepository`, `CorporateEventRepository`, `HoldingRepository`, `AllocationRepository` e `AssetSettingsRepository` passam a ser construídos com `(session, portfolio_id: uuid.UUID | None)`.
    - `None` = todas as carteiras da pessoa. Só leitura: exportação e exclusão da conta. Gravar com `None` levanta `ValueError`.
    - Todo `select`/`update`/`delete` dessas tabelas acrescenta `Table.portfolio_id == self._portfolio_id` quando não é `None`.
    - Todo insert grava `portfolio_id`.
    - `index_elements` de `ON CONFLICT` trocam `"user_id"` por `"portfolio_id"`.
  - `PortfolioRepository(session)`:
    - `list_rows(user_id) -> Sequence[PortfolioRow]`, a principal primeiro e depois por `created_at`;
    - `asset_counts(user_id) -> dict[uuid.UUID, int]`;
    - `get(user_id, portfolio_id) -> PortfolioRow | None`;
    - `main(user_id) -> PortfolioRow` (sempre existe);
    - `add(user_id, name, *, is_main=False) -> PortfolioRow`;
    - `rename(user_id, portfolio_id, name) -> bool`;
    - `make_main(user_id, portfolio_id) -> bool` (dois `UPDATE` na mesma transação: tira a marca da atual e põe na nova; um `UPDATE` único falha conforme a ordem das linhas, provado no teste `test_make_main_works_whatever_the_order_of_the_rows`);
    - `delete(user_id, portfolio_id) -> bool` (nunca a principal: `WHERE NOT is_main`);
    - `count(user_id) -> int`.

- [ ] **Passo 1: testes que falham**
  - `test_rows_of_one_portfolio_are_invisible_from_another`: duas carteiras da mesma pessoa, um lançamento em cada; `LedgerRepository(s, p1).list_trades(user)` só traz o da p1, e com `None` traz os dois.
  - `test_the_same_dedupe_key_fits_in_two_portfolios`.
  - `test_writing_without_a_portfolio_is_refused` (`ValueError`).
  - `test_make_main_moves_the_flag`: depois dele, `main(user).id == p2` e há uma só `is_main`.
  - `test_the_main_portfolio_cannot_be_deleted`.
- [ ] **Passo 2:** `uv run pytest apps/api/tests/adapters/persistence/test_portfolio_scope.py`. Deve **falhar**.
- [ ] **Passo 3:** implementar. A mudança é mecânica, método a método; `grep -n 'user_id ==' repositories.py` lista os pontos.
- [ ] **Passo 4:** o arquivo deve **passar**.
- [ ] **Passo 5:** commit junto com a Task 1: `feat(api): portfolios table and repositories scoped to a portfolio`.

### Task 3: Dependência `current_portfolio`, cadastro e rotas existentes

**Arquivos:**

- Modificar: `apps/api/src/carteira/api/deps.py`, `apps/api/src/carteira/application/auth.py` (`register` cria a principal), todas as rotas que usam os repositórios da Task 2 e `application/account.py` (`AccountData` com `portfolio_id=None`; `EXPORT_VERSION = 8`).
- Teste: `apps/api/tests/api/test_portfolio_header.py`

**Interfaces:**

- **Produz:**
  - `PORTFOLIO_HEADER = "X-Carteira-Portfolio"`.
  - `current_portfolio(request, user_id: CurrentUserId, db) -> uuid.UUID`:
    - sem header, a principal;
    - header que não é UUID, ou carteira de outra pessoa, levanta `HTTPException(404, "Carteira não encontrada.")`.
  - `CurrentPortfolio = Annotated[uuid.UUID, Depends(current_portfolio)]`.
  - `main_portfolio(user_id, db) -> uuid.UUID` (para `/tax` e `/reserve`).
  - As fábricas `ledger`, `income`, `events`, `holdings`, `allocation`, `asset_settings` e `import_repositories` recebem `CurrentPortfolio`; as de `/tax` e `/reserve` usam `main_portfolio`.

- [ ] **Passo 1: testes que falham**
  - `test_without_the_header_the_main_portfolio_is_used`.
  - `test_trades_go_to_the_portfolio_in_the_header` (POST `/trades` com o header da carteira 2; GET sem header não mostra o lançamento).
  - `test_another_persons_portfolio_is_404` (B manda o id da carteira de A em `GET /portfolio`, `POST /trades` e `POST /imports`: 404 nas três, e nada gravado).
  - `test_a_malformed_header_is_404`.
  - `test_tax_always_uses_the_main_portfolio` (venda na carteira 2 não aparece em `GET /tax/monthly`, nem com o header da 2).
  - `test_the_same_file_imports_into_two_portfolios`.
  - `test_export_v8_lists_portfolios`.
  - `test_registering_creates_the_main_portfolio`.
- [ ] **Passo 2:** `uv run pytest apps/api/tests/api/test_portfolio_header.py`. Deve **falhar**.
- [ ] **Passo 3:** implementar. As rotas trocam `Depends(ledger)` e companhia pelas fábricas novas, sem outra mudança.
- [ ] **Passo 4:** `uv run pytest -q` **inteiro** deve passar. Os testes antigos não mandam o header, então devem continuar verdes pela principal.
- [ ] **Passo 5:** atualizar os READMEs (`api/`, `routes/`, `application/`) e fazer o commit `feat(api): active portfolio header, main portfolio for tax and reserve, export v8`.

### Task 4: Rotas `/portfolios`

**Arquivos:**

- Criar: `apps/api/src/carteira/api/routes/portfolios.py` e `apps/api/src/carteira/application/portfolios.py`
- Modificar: `apps/api/src/carteira/api/main.py`
- Teste: `apps/api/tests/api/test_portfolios_routes.py`

**Interfaces:**

- **Produz:**
  - `MAX_PORTFOLIOS = 10`.
  - `PortfolioOut(id, name, is_main, assets, created_at)`.
  - `PortfolioIn(name: str, 1..60)`.
  - Casos de uso:
    - `create(repo, audit, user_id, name) -> PortfolioRow` (422 acima de 10; nome normalizado NFKC e recusado por `looks_like_account`);
    - `rename(...)`;
    - `make_main(...)`;
    - `remove(...)` (`MainPortfolioError` → 409).
  - Auditoria: `portfolio.created`, `portfolio.renamed`, `portfolio.main_changed`, `portfolio.deleted` (com o nome, sem valores).

- [ ] **Passo 1: testes que falham**
  - `test_list_starts_with_the_main_portfolio`.
  - `test_create_rename_and_delete` (apagar leva os lançamentos da carteira; a principal fica intacta).
  - `test_the_main_portfolio_cannot_be_deleted` (409).
  - `test_at_most_ten_portfolios` (422 na 11ª).
  - `test_make_main_moves_the_tax` (um lançamento de venda só na carteira 2; depois de tornar a 2 principal, `GET /tax/monthly` mostra a venda).
  - `test_names_refuse_account_numbers` (422).
  - `test_portfolios_are_isolated`: B não lista, renomeia, apaga nem torna principal a carteira de A (404 em todas).
- [ ] **Passo 2:** `uv run pytest apps/api/tests/api/test_portfolios_routes.py`. Deve **falhar**.
- [ ] **Passo 3:** implementar.
- [ ] **Passo 4:** deve passar. Rodar também `uv run ruff check . && uv run mypy`.
- [ ] **Passo 5:** atualizar `routes/README.md`, a tabela "Rotas atuais" de `api/README.md` e o threat model (linha de Elevation: header de carteira conferido contra a sessão). Commit `feat(api): create, rename, delete and switch the main portfolio`.

### Task 5: ADR 0009

- [ ] Skill `adr`: `docs/adr/0009-varias-carteiras-por-pessoa.md`. Registrar a decisão (repositório amarrado à carteira + FK composta + IR na principal) e as alternativas: coluna em todas as consultas da aplicação, carteira como "usuário filho" e esquema por carteira. Linha no índice. Entra no commit da Task 4.

### Task 6: Web (seletor, header e telas)

**Arquivos:**

- Modificar: `apps/web/src/lib/api.ts` (header em `send`; `listPortfolios`, `createPortfolio`, `renamePortfolio`, `makeMainPortfolio`, `deletePortfolio`; tipo `Portfolio`), `apps/web/src/components/portfolio-provider.tsx` (carteira ativa) e `apps/web/src/components/app-shell.tsx` (seletor no topo).
- Criar: `apps/web/src/lib/active-portfolio.ts`, `apps/web/src/components/portfolio-switcher.tsx` e `apps/web/src/app/carteiras/` (gerenciar: criar, renomear, tornar principal, apagar).
- Teste: `apps/web/src/lib/active-portfolio.test.ts` e `apps/web/src/lib/api.test.ts`.
- `next.config`: rewrite de `/api/portfolios/*`.

**Interfaces:**

- **Produz:**
  - `getActivePortfolio(): string | null`, `setActivePortfolio(id: string | null)` (`localStorage` com `try/catch`, chave `carteira:active-portfolio`).
  - `send` acrescenta `X-Carteira-Portfolio` quando há uma carteira ativa.
  - No provider, `portfolios` e `activePortfolio`; `switchPortfolio(id)` recarrega tudo.
  - Um 404 com `detail === "Carteira não encontrada."` volta para a principal, com `setActivePortfolio(null)`, e recarrega.

- [ ] **Passo 1: testes que falham (Vitest)**
  - `send manda o header da carteira ativa`.
  - `sem carteira ativa, não manda o header`.
  - `localStorage indisponível não quebra`.
- [ ] **Passo 2:** `pnpm --filter @carteira/web exec vitest run`. Deve **falhar**.
- [ ] **Passo 3:** implementar.
  - **Seletor:** botão com o nome da carteira ativa; o menu lista as carteiras com a marca "Principal" e o nº de ativos, mais "Nova carteira" e "Gerenciar carteiras".
  - **Imposto:** aviso "O imposto é sempre calculado na sua carteira principal (nome)."
  - **Classe do ativo:** aviso "A classe vale para todas as suas carteiras."
  - **Trocar a principal:** confirmação.
- [ ] **Passo 4:** `pnpm test && pnpm typecheck && pnpm lint`.
- [ ] **Passo 5:** atualizar os READMEs de `components`, `lib`, `app/carteiras` e `docs/fluxos.md`. Commit `feat(web): portfolio switcher and the portfolios page`.

### Task 7: QA no navegador, revisões e PR

- [ ] QA Playwright + axe (conta fictícia):
  1. criar a "Carteira 2";
  2. lançar uma compra nela;
  3. trocar de carteira e ver que a principal não mudou;
  4. Imposto mostra o aviso da principal;
  5. tornar a 2 principal;
  6. apagar a 2 (recusado enquanto for principal);
  7. celular a 390 px.
- [ ] Rodar o gate `uv run pre-commit run --all-files && uv run pytest`, mais `pnpm test`.
- [ ] Rodar `/security-check`; delegar ao `security-auditor` e ao `code-reviewer`. Achado crítico ou alto bloqueia.
- [ ] Linha no histórico do threat model. Push e PR contra `main` (ou contra a `feat/security-hardening`, se o #39 ainda estiver aberto).
