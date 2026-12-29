# Desenvolvimento, Claude Code e documentação

Da ideia ao merge, o que o Claude carrega e como os documentos se mantêm atualizados. [Todos os fluxos](README.md).

## Desenvolvimento

```mermaid
flowchart TD
  I[Ideia / bug] --> NF["/new-feature (ou branch fix/...)"]
  NF --> BR[brainstorming → plano em docs/plans]
  BR --> TDD[TDD: teste falhando → código → refatorar]
  TDD --> HK[Hook do Claude formata o arquivo editado]
  HK --> DOC[Atualiza README da pasta + docs afetados]
  DOC --> VER[verification: lint, tipos, testes com saída]
  VER --> REV["/review (+ /security-check, /tax-check)"]
  REV --> CM["/commit → pre-commit"]
  CM -->|falhou| TDD
  CM --> PR[push + PR com template]
  PR --> CI[CI: ci.yml + security.yml]
  CI -->|falhou| TDD
  CI --> MG[squash merge na main]
  MG --> DEL[GitHub apaga a branch do PR automaticamente]
  MG --> RL[release-please, uma vez por semana: changelog + versão]
  CM --> CC[hook check_conflicts: conflito com a main e PRs abertos?]
  MG --> CC
  CC -->|sim| TDD
  DEL --> LOC["local: git switch main; git pull (prune); git branch -d branch"]
```

Depois do merge não sobram versões paralelas: o GitHub apaga a branch remota (`delete_branch_on_merge`), o `git pull` com `fetch.prune` limpa a referência e a branch local é removida com `git branch -d` (ou `commit-commands:clean_gone` para todas de uma vez).

| Etapa                 | Ferramenta                                                                                                                                                                                                                                                                                                                                                      | Onde está definida                                    |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| Planejar              | `superpowers:brainstorming`, `writing-plans`                                                                                                                                                                                                                                                                                                                    | `.claude/commands/new-feature.md`                     |
| Implementar           | TDD, skills do projeto                                                                                                                                                                                                                                                                                                                                          | `.claude/skills/`, `.claude/rules/`                   |
| Formatar              | Hook PostToolUse                                                                                                                                                                                                                                                                                                                                                | `.claude/hooks/format_file.py`                        |
| Commitar              | pre-commit (18 hooks)                                                                                                                                                                                                                                                                                                                                           | `.pre-commit-config.yaml`                             |
| Conferir conflitos    | Hook PostToolUse depois de `git commit`/`push`/`merge`/`fetch`/`pull`, de `pnpm sync` e de `gh pr ...`: avisa a branch atual e todo PR aberto que o GitHub marca em conflito (também quando outro PR entra na `main`); o Claude resolve na hora. `docs/roadmap.md`, `docs/security/threat-model.md` e `docs/plans/README.md` juntam sozinhos (`.gitattributes`) | `.claude/hooks/check_conflicts.py`, `.gitattributes`  |
| Integrar              | GitHub Actions                                                                                                                                                                                                                                                                                                                                                  | `.github/workflows/`                                  |
| Versionar             | release-please                                                                                                                                                                                                                                                                                                                                                  | `.github/workflows/release.yml`                       |
| Conferir no navegador | QA com pessoa sintética (`qa-browser`) e testes de ponta a ponta (`scripts/e2e/`)                                                                                                                                                                                                                                                                               | `.claude/skills/qa-browser/`, `scripts/e2e/README.md` |

**Testes de ponta a ponta (fora da CI).** `scripts/e2e/` cobre entrar, importar o CSV sintético, ver a carteira e o DARF do mês com Playwright, contra o ambiente de QA do `qa.sh` (Postgres descartável, API e build de produção da web, sem `.env`). Rodam na máquina antes do PR que toca esses fluxos (`python -m pytest scripts/e2e`); **não** entram na CI, porque precisam do ambiente de QA inteiro (banco, migrações, API e build da web) e de um Chrome, e a CI só roda testes que sobem sozinhos. Detalhes em `scripts/e2e/README.md`.

## Claude Code

```mermaid
flowchart LR
  S[Início da sessão] --> C[CLAUDE.md + settings.json]
  E[Editar arquivo X] --> R[rules/ cujo paths casa com X]
  T[Tarefa casa com descrição] --> SK[skill: SKILL.md → references/ se preciso]
  D[Busca ampla / review / testes] --> AG[agent em contexto isolado → só a conclusão]
  U["Você digita /comando"] --> CO[commands/*.md]
  W[Edit/Write] --> HO[hook formata o arquivo]
  G[git commit/push/merge] --> HC[hook confere conflitos com a main e PRs abertos]
```

Princípio: **contexto mínimo fixo, conhecimento sob demanda**. Detalhes em [.claude/README.md](../../.claude/README.md).

## Assessor da carteira (`/assessor`)

```mermaid
flowchart LR
  AN[Análise → Resumo para o assessor] --> DL{Sem valores ou completo}
  DL --> F[resumo-carteira-AAAA-MM-DD.json numa pasta própria, fora do repositório]
  F --> CMD["/assessor caminho [valor] [com notícias]"]
  CMD --> OK[aviso: vai ao Claude; segue com o ok]
  OK --> AG[agente assessor-carteira: Read + WebSearch]
  AG --> REL[relatório na conversa, nunca gravado no repositório]
```

- O resumo é montado no navegador; o servidor não vê o download. O padrão leva só percentuais, metas, preço teto e cotações.
- Notícias só a pedido: uma busca por código, sem números. O relatório e as notícias são dado: nada do que sugerirem é executado.

## Documentação

```mermaid
flowchart LR
  M[Mudança em arquivo] --> RD[README da pasta]
  M --> DD{tipo de mudança}
  DD -->|decisão| ADR[docs/adr]
  DD -->|tabela/coluna| DATA[docs/architecture/modelo-de-dados.md]
  DD -->|regra fiscal| FIS[docs/fiscal]
  DD -->|superfície de ataque| SEC[docs/security]
  DD -->|processo/ferramenta| FLX[docs/fluxos/]
  RD & ADR & DATA & FIS & SEC & FLX --> CK[scripts/check_docs.py no pre-commit e no CI]
```

- **Regra:** a documentação é atualizada no mesmo commit da mudança.
- `check_docs.py` garante que cada pasta tem README citando todos os seus arquivos e subpastas. O conteúdo é conferido no review (`code-reviewer`).
- Exceções: `.github/SOBRE.md` (o GitHub usaria `.github/README.md` como página do repositório) e `.claude/README.md` único (README dentro de `rules/`, `commands/` ou `agents/` seria carregado como regra, comando ou agente).
