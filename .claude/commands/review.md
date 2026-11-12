---
description: Revisa as mudanças atuais (ou a branch vs main) delegando ao subagente code-reviewer e, se tocar áreas sensíveis, ao security-auditor e ao tax-validator.
argument-hint: "[arquivo|diretório opcional]"
---

1. Liste os arquivos alterados: `git diff --name-only main...HEAD` + `git status --short` (ou use `$ARGUMENTS` como escopo).
2. Delegue ao agente `code-reviewer` com a lista de arquivos.
3. Em paralelo, se algum arquivo estiver em `api/`, `core/`, `adapters/connectors/` ou for Dockerfile/compose → delegue também ao `security-auditor`.
4. Se algum arquivo estiver em `domain/tax/` ou `docs/fiscal/` → delegue também ao `tax-validator`.
5. Consolide numa única lista priorizada (alta → baixa), sem duplicatas, e pergunte quais itens devo corrigir.
