# Carteira Pessoal

Sistema pessoal/familiar para consolidar investimentos (ações, FIIs, ETFs BR/exterior, stocks, REITs, BDRs, Tesouro, renda fixa, fundos), proventos automáticos, apuração de IR/DARF/IRPF e uma central financeira (contas, cartões, OFX, categorização de gastos).
Multiusuário (você + familiares, dados isolados), web responsiva/PWA, roda local e depois via Cloudflare Tunnel.
Idioma: docs, UI e conversa em pt-BR; código, nomes de arquivo e commits em inglês.

## Comandos (sempre a partir da raiz)

| Ação | Comando |
|---|---|
| Setup | `uv sync` · `pnpm install` · `uv run pre-commit install` · `cp .env.example .env` |
| Banco local | `docker compose up -d db` |
| API dev | `uv run uvicorn carteira.api.main:app --reload` |
| Web dev | `pnpm dev:web` |
| Lint | `uv run ruff check . && uv run mypy` · `pnpm lint && pnpm typecheck` |
| Formatar | `uv run ruff format .` · `pnpm format` |
| Testes | `uv run pytest` · `uv run pytest -m fiscal` · `pnpm test` |
| Tudo (gate) | `uv run pre-commit run --all-files && uv run pytest` |
| Build | `pnpm build` · `docker build -f apps/api/Dockerfile .` |
| Deploy | Não existe deploy automatizado. **Nunca** faça deploy em prod. |

## Mapa

```
apps/api/src/carteira/
  domain/        regras puras (posição, PM, proventos, IR); sem I/O
  application/   casos de uso (importar, apurar, recalcular)
  adapters/      persistence/, connectors/ (B3, OFX, notas, Pluggy), market_data/
  api/           FastAPI: rotas, schemas, auth
  core/          config, logging com redação de PII, crypto
apps/api/tests/  espelha src/; fixtures/ só sintéticas
apps/web/        Next.js 16 (App Router, PWA), lib/format.ts p/ dinheiro
docs/            adr/, fiscal/, security/, domain/, data/, architecture/, runbooks/, plans/
.claude/         rules/ (por caminho), skills/, agents/, commands/, hooks/
```

## Regras inegociáveis

- **Nunca** commitar ou ler segredos (`.env`, chaves, tokens) nem dados reais (extratos, notas, prints em `img-exemplo/`).
- **Nunca** deploy, force push, `--no-verify` ou `reset --hard` sem pedido explícito.
- Dinheiro = `Decimal`/`NUMERIC` com moeda; nunca float. Datas com fuso (ver regra money-and-dates).
- Todo dado de usuário filtrado por `user_id` vindo da sessão; recurso alheio = 404; endpoint novo tem teste de isolamento.
- Importações idempotentes (`dedupe_key`); posições/PM/IR são derivados do ledger, nunca editados à mão.
- Regra fiscal só com fonte legal + vigência + caso documentado; nunca inventar alíquota/limite. Em dúvida: perguntar.
- PII (CPF, contas, tokens) cifrada e nunca logada. Dados a terceiros (Pluggy, LLM) só com opt-in.
- Testes só com dados sintéticos/anonimizados. TDD para domínio e bug fix.
- Commits pequenos em Conventional Commits com corpo detalhado (`/commit`); nunca direto na `main`.

## Skills por situação

| Situação | Usar |
|---|---|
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
- Decisões: `docs/adr/` (comece por `0001`). Roadmap e fases: `docs/roadmap.md`.
- Fiscal: `docs/fiscal/` + skill `tax-rules`. Segurança: `docs/security/threat-model.md`.
- Glossário PT-BR ↔ código: `docs/domain/glossario.md`.

## Uso eficiente (tokens)

- Este arquivo é mínimo de propósito; conhecimento específico vive em rules (por caminho) e skills (sob demanda).
- Pastas pesadas/sensíveis bloqueadas por `permissions.deny` (dados, `.venv`, `node_modules`, builds, lockfiles).
- Exploração ampla → agente `explorer`; review → `code-reviewer`; tragam só a conclusão.
- Prefira Grep/Glob direcionados e leitura por trecho a abrir arquivos inteiros.
- `/clear` entre tarefas não relacionadas; `/compact <foco>` ao fim de etapas longas; plan mode para mudanças grandes.
