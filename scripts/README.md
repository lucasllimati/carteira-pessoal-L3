# scripts/: ferramentas do repositório

Scripts Python usados pelo pre-commit, pelo CI e pelos comandos do Claude. Rodam com `uv run python scripts/<nome>.py` a partir da raiz.

| Arquivo | Para que serve | Onde roda |
|---|---|---|
| `check_docs.py` | Garante a documentação por pasta: toda pasta com arquivos (ou mais de uma subpasta) tem README citando cada arquivo e subpasta. Exceções: `.github/` usa `SOBRE.md`, `.claude/` é documentado só em `.claude/README.md`, e subpastas de `apps/api/tests/` espelham `src/`. | pre-commit (sempre), CI (job api) |
| `pip_audit_lock.py` | Exporta o `uv.lock` para um requirements temporário (sem os pacotes locais do workspace) e roda `pip-audit --strict` sobre ele. | pre-commit (quando o lockfile ou um pyproject muda), CI (security), `/security-check` |

Regras: sem dependências além das do grupo dev; subprocess só com argumentos fixos (por isso o ruff libera S603/S607 nesta pasta).
