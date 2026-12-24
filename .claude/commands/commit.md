---
description: Gera mensagem de commit Conventional Commits (em português) com descrição detalhada a partir do diff staged e faz o commit.
argument-hint: "[escopo ou dica opcional]"
---

1. Rode `git diff --cached --stat` e `git diff --cached`. Se nada estiver staged, mostre `git status --short` e pergunte o que incluir (não use `git add -A` sem confirmação).
2. Se o diff misturar assuntos sem relação, proponha dividir em commits menores.
3. Escreva a mensagem em português (pt-BR, com acentos). Só o tipo, o escopo e as palavras-chave do formato (`BREAKING CHANGE:`, `Co-Authored-By:`) ficam em inglês, porque o CI e o release-please dependem deles:
   - Assunto: `<type>(<scope>): <verbo no presente, minúsculo, sem ponto final, ≤ 72 chars>`, ex.: `feat(positions): agrupa os ativos por classe`; o título do PR segue o mesmo padrão; tipos: feat, fix, refactor, perf, test, docs, build, ci, chore, security.
   - Escopos usuais: api, web, tax, import, finance, ui, db, claude, deps.
   - Corpo detalhado: por quê da mudança; o que mudou agrupado em bullets por área; decisões/trade-offs; impactos (migração, breaking change com `BREAKING CHANGE:`).
   - Rodapé de coautoria, se configurado.
4. Confirme que o diff não contém segredo, PII ou dado real, e que a documentação acompanha a mudança: README da pasta alterada e docs afetados (rode `uv run python scripts/check_docs.py`; se faltar, atualize antes de commitar).
5. Faça o commit com a mensagem via heredoc. Se o hook do pre-commit falhar, corrija a causa e crie um commit novo (nunca `--no-verify`, nunca `--amend` em commit já enviado).
6. Mostre `git log --oneline -1`.
7. **Revisão de conflitos** (sempre, depois do commit e do push): o hook `check_conflicts.py` compara a branch com a `origin/main` e com cada PR aberto. Se acusar conflito com a `main`, faça merge da `origin/main`, resolva mantendo os dois lados (em tabelas de README: uma linha por arquivo, tabela compacta sem espaços de alinhamento e sem separador duplicado), rode o pre-commit e envie. Se acusar conflito com outro PR, diga à pessoa a ordem de merge e resolva o segundo assim que o primeiro entrar. O hook também confere todos os PRs abertos da pessoa pelo GitHub (`CONFLICTING`) depois de `git fetch`, `pnpm sync` e de qualquer `gh pr create|view|checks|list|merge`, então quando um PR entra na `main` e outro passa a conflitar o aviso aparece sozinho: resolva na hora, sem esperar pedido (`docs/roadmap.md`, `docs/security/threat-model.md` e `docs/plans/README.md` juntam sozinhos pelo `.gitattributes`; confira se não ficou linha duplicada).

Contexto adicional: $ARGUMENTS
