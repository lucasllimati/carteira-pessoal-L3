---
description: Inicia uma feature nova no fluxo do projeto (brainstorming → plano → TDD → verificação → review), em branch própria.
argument-hint: "<descrição curta da feature>"
---

Feature: $ARGUMENTS

1. Crie a branch `feat/<slug>` a partir de `main` atualizada.
2. Use `superpowers:brainstorming` para fechar requisitos (pergunte só o que for decisão minha).
3. Use `superpowers:writing-plans` e salve o plano em `docs/plans/AAAA-MM-DD-<slug>.md`.
4. Identifique skills do projeto necessárias (tax-rules, new-connector, new-endpoint, migration, ui-component, pii-handling) e carregue só essas.
5. Implemente com `superpowers:test-driven-development`, em commits pequenos via `/commit`.
6. Antes de dizer que terminou: `superpowers:verification-before-completion` (lint, tipos, testes rodados e com saída mostrada).
7. Rode `/review` e, se aplicável, `/security-check` e `/tax-check`.
8. Se houve decisão de arquitetura, crie ADR com a skill `adr`.
