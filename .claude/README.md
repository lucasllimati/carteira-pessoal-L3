# .claude/: configuração do Claude Code

Ensina o Claude Code a trabalhar neste projeto gastando o mínimo de contexto: o essencial fica no `CLAUDE.md` da raiz, e o resto é carregado só quando for útil.

> Esta pasta tem **um único README**. Um `README.md` dentro de `rules/`, `commands/` ou `agents/` seria carregado pelo Claude Code como regra, comando ou agente. O `scripts/check_docs.py` exige que todo arquivo daqui seja citado neste documento.

## Como o Claude carrega cada parte

| Parte | Quando entra no contexto | Custo |
| --- | --- | --- |
| `CLAUDE.md` (raiz) | Sempre, no início da sessão | Fixo; por isso é curto |
| `settings.json` | Sempre (lido pelo harness, não pelo modelo) | Zero |
| `rules/*.md` | Automaticamente quando o arquivo em edição casa com o `paths:` da regra | Só a regra relevante |
| `skills/<nome>/SKILL.md` | Quando a tarefa casa com a `description` ou você pede a skill | Só o corpo curto; `references/` sob demanda |
| `agents/*.md` | Quando o Claude delega; roda em contexto isolado e devolve só a conclusão | Fora do contexto principal |
| `commands/*.md` | Quando você digita `/<nome>` | Só ao usar |
| `hooks/` | Executado pelo harness após Edit/Write e após comandos `git commit`/`push`/`merge`; o modelo não lê | Zero |

## settings.json

Configuração versionada e compartilhada (a pessoal fica em `settings.local.json`, ignorado pelo git).

- `permissions.allow`: comandos seguros que rodam sem pedir confirmação (pytest, ruff, mypy, sqlfluff lint, pre-commit, pip-audit, uv tree, pnpm lint/typecheck/test/build/audit e os mesmos com `--filter @carteira/web`, git status/branch).
- `permissions.deny`, que vence qualquer `allow`:
  - **segredos:** leitura/escrita de `.env*`, `secrets/`, `*.pem`, `*.key`, `*.age` (isso inclui o `.env.example`, que deve ser editado à mão);
  - **dados reais:** `img-exemplo/`, `images-exemplo/`, OFX na raiz e extratos (OFX, PDF, planilhas) em `~/Downloads`;
  - **economia de tokens:** `data/`, `uploads/`, `backups/`, `node_modules`, `.venv`, `.next`, builds, coverage, caches, notebooks e lockfiles;
  - **destrutivos:** `rm -rf`, force push, `--no-verify`, `git reset --hard`, `cat .env`, qualquer deploy para prod e o compose de prod.
- `hooks.PostToolUse`: após `Edit|Write|MultiEdit`, roda `hooks/format_file.py`; após `Bash`, roda `hooks/check_conflicts.py` (só age depois de `git commit`/`push`/`merge`/`fetch`/`pull`, de `pnpm sync` e de `gh pr create|view|checks|list|merge`).

## hooks/

| Arquivo | O que faz |
| --- | --- |
| `format_file.py` | Lê o JSON do hook no stdin, pega `tool_input.file_path` e formata **só aquele arquivo**: `.py` → `ruff format` + `ruff check --fix`; `.sql` → `sqlfluff fix` (ambos com `uv run --no-sync`, para uma edição nunca disparar instalação/build de pacote sem confirmação); arquivos de `apps/web` → `prettier --write` chamado direto pelo `node` (no Windows o `pnpm` é um `.cmd`, que o subprocess não executa sem shell). Ignora caminhos fora do repositório. Nunca bloqueia: executável ausente ou erro vão para stderr e o exit é 0. |
| `check_conflicts.py` | Depois de `git commit`, `push`, `merge`, `fetch` ou `pull`, de `pnpm sync` e de `gh pr create`/`view`/`checks`/`list`/`merge`: `git fetch` e `gh pr list --author @me`. (1) Cada PR aberto da pessoa que o GitHub marca `CONFLICTING` com a `main` (o caso de quando um PR entra e os outros passam a conflitar: nenhum commit dispara nada nessa hora, mas qualquer `gh pr` ou o `pnpm sync` depois do merge já avisa; o PR do release-please fica de fora). (2) Numa branch que não é a `main`, `git merge-tree` (sem tocar no working tree) do HEAD contra a `origin/main` e a branch de cada PR aberto. Havendo conflito, devolve ao Claude a lista e o que fazer **sem esperar pedido** (merge da `origin/main` na branch, manter os dois lados, `check_docs`, push normal, nunca force push; ou combinar a ordem de merge entre PRs). Nunca bloqueia: rede, `gh` ausente ou erro viram silêncio. Testes em `apps/api/tests/test_check_conflicts_hook.py`. |

## rules/ (carregadas por caminho)

| Arquivo | Vale para | Conteúdo |
| --- | --- | --- |
| `python.md` | `apps/api/**/*.py` | Camadas, tipagem estrita, erros, logging sem PII |
| `money-and-dates.md` | código da API, migrações, web | `Decimal`, `NUMERIC`, moeda, câmbio datado, fuso horário |
| `sql.md` | `*.sql`, migrações, persistência | Nomes, `user_id`, colunas obrigatórias, proibido `SELECT *`, upsert, migrações |
| `pipelines.md` | conectores, market data, importações (B3, notas, aluguel, Finanças), limpeza | upload → parsed → ledger, idempotência, revalidação dos ativos tocados, provedores, qualidade de dados |
| `testing.md` | testes da API e da web | O que testar, propriedades, golden files, isolamento, dados sintéticos |
| `fiscal.md` | `domain/tax`, testes fiscais, `docs/fiscal` | Regras versionadas, fonte legal, compensação, DARF, revisão fiscal |
| `security.md` | API, core, adapters, web, Docker | Authz, auth, criptografia, upload, LGPD |
| `frontend.md` | `apps/web/**` | Next 16, dinheiro, estados de tela, mobile, a11y |

## skills/ (sob demanda)

Cada skill é uma pasta com `SKILL.md` (quando usar + passos) e, se precisar, `references/` com detalhes carregados só quando necessário.

| Skill | Use quando |
| --- | --- |
| `tax-rules` | Criar/alterar cálculo de IR, DARF, IRPF; regras por categoria com status `confirmar` |
| `new-connector` | Nova fonte de dados (B3, OFX, notas, template, Pluggy, provedores de mercado) |
| `new-endpoint` | Criar/alterar rota HTTP com authz e teste de isolamento |
| `pii-handling` | Campo/tabela com dado pessoal, logs, exportar/apagar dados, serviço externo |
| `ui-component` | Tela ou componente novo (padrões de tela, checklist de UX) |
| `migration` | Alterar modelo SQLAlchemy / schema do banco |
| `data-doc` | Dicionário de dados, ER em Mermaid, README de conector |
| `sql-review` | Query lenta ou agregação nova (EXPLAIN, índices) |
| `adr` | Registrar decisão de arquitetura |
| `project-map` | **Antes de explorar:** mapa funcionalidade → arquivos (domínio, rota, tela, testes, ADR) e "onde mexer para...". O `check_docs.py` recusa caminho do mapa que não existe; ao mover ou criar arquivos de uma funcionalidade, atualize a linha dela |
| `qa-browser` | Conferir telas no navegador: `scripts/qa.sh` sobe banco de demonstração, API e web sem ler o `.env`; `scripts/qa_kit.py` traz pessoa sintética, axe, rolagem lateral e prints para roteiros Playwright; `scripts/screens.py` fotografa e mede todas as telas |

## agents/ (contexto isolado)

| Arquivo | Ferramentas | Delegue quando |
| --- | --- | --- |
| `code-reviewer.md` | só leitura | Revisar diff antes do PR |
| `test-writer.md` | leitura + escrita + bash | Escrever testes para código existente |
| `security-auditor.md` | só leitura | Mudanças em auth, rotas, uploads, conectores, cripto, infra |
| `tax-validator.md` | só leitura | Mudanças no motor fiscal |
| `explorer.md` | só leitura | Perguntas amplas sobre o código |
| `assessor-carteira.md` | só leitura + busca na web | Análise da carteira a partir do resumo baixado na tela Análise (metas × real, oportunidades, próximo aporte, notícias só com pedido e só com os códigos) |
| `ux-ui-reviewer.md` | só leitura (Sonnet) | Revisão de UX/UI: caminhos, textos, acessibilidade, celular |
| `data-engineer.md` | só leitura (Sonnet) | Modelo de dados, consultas, migrações, conectores, backup |
| `data-analyst.md` | só leitura (Sonnet) | Métricas e gráficos: coerência, definições, perguntas sem resposta |
| `usuario-final.md` | só leitura (Sonnet) | Uso por um familiar leigo: onde trava, confiança, primeiros passos |
| `qa-analyst.md` | leitura + testes (Sonnet) | Cobertura, casos de borda, testes frágeis, roteiro de regressão |
| `consultor-investimentos.md` | só leitura (Sonnet) | O produto ajuda a decidir bem? (não analisa carteira de ninguém) |

## commands/ (atalhos `/nome`)

| Arquivo | Comando | Faz |
| --- | --- | --- |
| `review.md` | `/review` | Revisão do diff com os agentes certos |
| `commit.md` | `/commit` | Mensagem Conventional Commits detalhada, em português, + commit |
| `doc-connector.md` | `/doc-connector <nome>` | README do conector + dicionário de dados |
| `security-check.md` | `/security-check` | gitleaks, pip-audit, pnpm audit, ruff S + auditor |
| `new-feature.md` | `/new-feature <descrição>` | Branch + fluxo superpowers (plano, TDD, verificação) |
| `tax-check.md` | `/tax-check [categoria]` | Testes fiscais + validador fiscal |
| `assessor.md` | `/assessor <resumo.json> [valor] [com notícias]` | Relatório do assessor da carteira (nunca gravado no repositório: tem valores reais) |
| `revisao-geral.md` | `/revisao-geral [papéis ou área]` | Revisão por papéis com plano priorizado em `docs/plans/` (pergunta quais rodar antes de gastar) |

## Como alterar

1. Edite ou crie o arquivo na subpasta certa (frontmatter obrigatório em rules, skills, agents e commands).
2. Atualize **este README** (tabela correspondente); `uv run python scripts/check_docs.py` valida.
3. Commit com escopo `claude` (ex.: `docs(claude): add migration skill`).
