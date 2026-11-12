# .vscode/: configuração compartilhada do editor

| Arquivo | Para que serve |
|---|---|
| `settings.json` | Formatar ao salvar; formatter por linguagem (ruff para Python, prettier para TS/JSON/CSS, sqlfluff para SQL); interpretador do `.venv`; pytest em `apps/api/tests`; TypeScript da versão do projeto; esconde caches e exclui da busca as pastas pesadas e privadas (`node_modules`, `.venv`, `.next`, lockfiles, `data/`, `img-exemplo/`). |
| `extensions.json` | Extensões recomendadas (ruff, Python, mypy, prettier, eslint, Tailwind, sqlfluff, EditorConfig, GitHub Actions, Mermaid, Docker, Claude Code). O VS Code oferece instalar ao abrir o projeto. |

Preferências pessoais ficam nas configurações de usuário do VS Code, não aqui. O `.gitignore` versiona só estes três arquivos da pasta.
