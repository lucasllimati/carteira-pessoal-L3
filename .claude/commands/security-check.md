---
description: Roda a bateria local de segurança (gitleaks, pip-audit, pnpm audit, ruff S) e a revisão de segurança do diff atual.
---

1. Rode e resuma (só falhas/achados):
   - `uv run pre-commit run gitleaks --all-files`
   - `uv run python scripts/pip_audit_lock.py` (audita o `uv.lock`, sem o código local editável)
   - `pnpm audit --audit-level high`
   - `uv run ruff check --select S .`
2. Delegue ao agente `security-auditor` com os arquivos alterados vs `main`.
3. Se o diff toca auth, upload, SQL ou API pública, aplique também a skill `owasp-top-10`.
4. Consolide: tabela `severidade | origem | achado | ação`. Bloqueante: qualquer crítico/alto.
5. Se a superfície de ataque mudou, proponha a atualização de `docs/security/threat-model.md`.
