# Carteira Pessoal

Sistema pessoal/familiar para consolidar investimentos (ações, FIIs, ETFs BR/exterior, stocks, REITs, BDRs, Tesouro, renda fixa, fundos), proventos automáticos, apuração de IR/DARF/IRPF e uma central financeira (contas, cartões, OFX, categorização de gastos).
Multiusuário (você + familiares, dados isolados), web responsiva/PWA, roda local e depois via Cloudflare Tunnel.
Idioma: docs, UI, conversa, commits e PRs em pt-BR; código, nomes de arquivo e de branch em inglês.

## Comandos (sempre a partir da raiz)

| Ação | Comando |
| --- | --- |
| Setup | `uv sync` · `pnpm install` · `uv run pre-commit install` · `cp .env.example .env` |
| Banco local | `docker compose up -d db` · `uv run alembic -c apps/api/alembic.ini upgrade head` |
| API dev | `uv run uvicorn carteira.api.main:app --reload` |
| Web dev | `pnpm dev:web` |
| Uso local em modo de produção | `pnpm start:prod` (quem roda é o dono; `docs/runbooks/production.md`) |
| Lint | `uv run ruff check . && uv run mypy` · `pnpm lint && pnpm typecheck` |
| Formatar | `uv run ruff format .` · `pnpm format` |
| Testes | `uv run pytest` · `uv run pytest -m fiscal` · `pnpm test` |
| Tudo (gate) | `uv run pre-commit run --all-files && uv run pytest` |
| Docs / audit | `uv run python scripts/check_docs.py` · `uv run python scripts/pip_audit_lock.py` |
| Depois do merge | `pnpm sync` (atualiza a `main`, apaga branches/worktrees já mesclados e as tags locais; `--dry-run` só mostra) |
| Build | `pnpm build` · `docker build -f apps/api/Dockerfile .` |
| Deploy | Não existe deploy automatizado. **Nunca** faça deploy em prod. |

## Mapa

```text
apps/api/src/carteira/
  domain/        regras puras (posição, PM, proventos, IR, finanças); sem I/O
  application/   casos de uso (importar, apurar, Finanças, família)
  adapters/      persistence/, connectors/ (B3, notas SINACOR, OFX, planilhas), market_data/
  api/           FastAPI: rotas, schemas, auth
  core/          config, logging com redação de PII, crypto, backup
  admin.py       comandos do administrador (convite, reset-link, backup, cleanup)
apps/api/migrations/  migrações Alembic
apps/api/tests/  espelha src/; fixtures/ só sintéticas
apps/web/        Next.js 16 (App Router), lib/api.ts (cliente), lib/format.ts p/ dinheiro
docs/            CONTEXTO-RAPIDO.md (comece aqui), fluxos/ (por área), roadmap.md, entregas.md, adr/, fiscal/, security/, domain/, architecture/ (inclui modelo de dados), runbooks/, plans/
scripts/         check_docs.py, pip_audit_lock.py, dev.py (pnpm start:all), anonymize_note.py
.claude/         rules/ (por caminho), skills/, agents/, commands/, hooks/ (índice em .claude/README.md)
```

Cada pasta tem README com o papel de cada arquivo: leia o da pasta antes de mexer nela.

## Regras inegociáveis

- **Nunca** commitar ou ler segredos (`.env`, chaves, tokens) nem dados reais (extratos, notas, prints em `img-exemplo/`).
- **Nunca** deploy, force push, `--no-verify` ou `reset --hard` sem pedido explícito.
- Dinheiro = `Decimal`/`NUMERIC` com moeda; nunca float. Datas com fuso (ver regra money-and-dates).
- Todo dado de usuário filtrado por `user_id` vindo da sessão; recurso alheio = 404; endpoint novo tem teste de isolamento.
- Importações idempotentes (`dedupe_key`); posições/PM/IR são derivados do ledger, nunca editados à mão.
- Regra fiscal só com fonte legal + vigência + caso documentado; nunca inventar alíquota/limite. Em dúvida: perguntar.
- PII (CPF, contas, tokens) cifrada e nunca logada. Dados a terceiros (Pluggy, LLM) só com opt-in.
- Testes só com dados sintéticos/anonimizados. TDD para domínio e bug fix.
- Commits pequenos em Conventional Commits, com assunto e corpo detalhado em português (`/commit`; só o tipo e o escopo ficam em inglês); o título do PR segue o mesmo padrão; nunca direto na `main`.
- **Documentação viva:** toda mudança atualiza, no mesmo commit, o README da pasta afetada e os docs relacionados (fluxos, ADR, dados, fiscal, threat model). `scripts/check_docs.py` bloqueia pasta/arquivo sem documentação. Mudou uma tela, aba ou função: atualize também `docs/telas.md`, o guia de quem usa.
- **Conflitos:** o hook `check_conflicts` avisa quando um PR aberto conflita com a `main` (também depois que outro PR entra). Resolva na hora, sem esperar pedido: merge da `origin/main` na branch, manter os dois lados, `check_docs`, push normal (nunca force push).
- **Segurança sempre:** antes de todo PR, rode `/security-check`; ao tocar auth, API, upload, conectores, cripto, Docker ou CI, delegue também ao `security-auditor`. Achado crítico ou alto bloqueia: corrija antes de seguir e registre no threat model.

## Skills por situação

| Situação | Usar |
| --- | --- |
| Feature nova | `/new-feature` (superpowers: brainstorming → writing-plans → TDD → verification) |
| Bug | `superpowers:systematic-debugging` |
| Cálculo fiscal | skill `tax-rules` → `/tax-check` |
| Nova fonte/importação | skill `new-connector` → `/doc-connector` |
| Rota da API | skill `new-endpoint` |
| Tabela/coluna | skill `migration` → `data-doc`; dado pessoal: `pii-handling` |
| Query lenta / agregação | skill `sql-review` |
| Tela/componente | skill `ui-component`, `frontend-design`, `dataviz`; revisão: `design:design-critique`, `design:accessibility-review`, `design:ux-copy` |
| Antes do PR | `/review`; `/security-check` se tocar auth/API/upload/conectores |
| Marco/liberar p/ família | `claude-security` (scan completo) + `security-review` |
| Dependências | `pip-audit` |
| Decisão de arquitetura | skill `adr` (ou `engineering:architecture`) |
| Planejamento patrimonial/fiscal | `conselho-patrimonial` |
| Conciliação de extratos | `finance:reconciliation` |

## Onde buscar mais

- Regras por tipo de arquivo: `.claude/rules/` (carregadas automaticamente pelo caminho).
- Comece por `docs/CONTEXTO-RAPIDO.md`. Fluxos por área: `docs/fluxos/`. Configuração do Claude: `.claude/README.md`.
- Decisões: `docs/adr/` (0001–0063; índice em `docs/adr/README.md`). Roadmap: `docs/roadmap.md`; o que depende do dono: `docs/plans/2026-12-07-pendencias.md`.
- Mapa funcionalidade → arquivos: skill `project-map`. Modelo de dados: `docs/architecture/modelo-de-dados.md`.
- Fiscal: `docs/fiscal/` + skill `tax-rules`. Segurança: `docs/security/threat-model.md`.
- Glossário PT-BR ↔ código: `docs/domain/glossario.md`.

## Uso eficiente (tokens)

- Este arquivo é mínimo de propósito; conhecimento específico vive em rules (por caminho) e skills (sob demanda).
- Pastas pesadas/sensíveis bloqueadas por `permissions.deny` (dados, `.venv`, `node_modules`, builds, lockfiles).
- Exploração ampla → agente `explorer`; review → `code-reviewer`; tragam só a conclusão.
- Prefira Grep/Glob direcionados e leitura por trecho a abrir arquivos inteiros.
- `/clear` entre tarefas não relacionadas; `/compact <foco>` ao fim de etapas longas; plan mode para mudanças grandes.
