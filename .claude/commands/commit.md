---
description: Gera mensagem de commit Conventional Commits (em inglês) com descrição detalhada a partir do diff staged e faz o commit.
argument-hint: "[escopo ou dica opcional]"
---

1. Rode `git diff --cached --stat` e `git diff --cached`. Se nada estiver staged, mostre `git status --short` e pergunte o que incluir (não use `git add -A` sem confirmação).
2. Se o diff misturar assuntos sem relação, proponha dividir em commits menores.
3. Escreva a mensagem em inglês:
   - Assunto: `<type>(<scope>): <imperativo, minúsculo, ≤ 72 chars>`; tipos: feat, fix, refactor, perf, test, docs, build, ci, chore, security.
   - Escopos usuais: api, web, tax, import, finance, ui, db, claude, deps.
   - Corpo detalhado: por quê da mudança; o que mudou agrupado em bullets por área; decisões/trade-offs; impactos (migração, breaking change com `BREAKING CHANGE:`).
   - Rodapé de coautoria, se configurado.
4. Confirme que o diff não contém segredo, PII ou dado real, e que a documentação acompanha a mudança: README da pasta alterada e docs afetados (rode `uv run python scripts/check_docs.py`; se faltar, atualize antes de commitar).
5. Faça o commit com a mensagem via heredoc. Se o hook do pre-commit falhar, corrija a causa e crie um commit novo (nunca `--no-verify`, nunca `--amend` em commit já enviado).
6. Mostre `git log --oneline -1`.

Contexto adicional: $ARGUMENTS
