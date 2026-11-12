---
description: Valida mudanças no motor fiscal (IR, PM, DARF, IRPF) delegando ao subagente tax-validator e roda os testes fiscais.
argument-hint: "[categoria opcional: acoes|fii|etf|bdr|exterior|renda-fixa|proventos|irpf]"
---

1. Rode `uv run pytest -m fiscal -q` e mostre o resumo.
2. Liste arquivos alterados em `domain/tax/`, `docs/fiscal/` e testes fiscais (`git diff --name-only main...HEAD`).
3. Delegue ao agente `tax-validator` com esses arquivos e a categoria `$ARGUMENTS` (se informada).
4. Apresente: resultado dos testes, divergências, regras ainda com status `confirmar` em uso e casos faltando.
