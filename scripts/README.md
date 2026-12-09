# scripts/: ferramentas do repositório

Scripts Python usados pelo pre-commit, pelo CI e pelos comandos do Claude. Rodam com `uv run python scripts/<nome>.py` a partir da raiz.

| Arquivo | Para que serve | Onde roda |
| --- | --- | --- |
| `check_docs.py` | Garante a documentação por pasta: toda pasta com arquivos (ou mais de uma subpasta) tem README citando cada arquivo e subpasta. Exceções: `.github/` usa `SOBRE.md`, `.claude/` é documentado só em `.claude/README.md`, e subpastas de `apps/api/tests/` espelham `src/`. Também recusa caminho citado no mapa do projeto (`.claude/skills/project-map/SKILL.md`) que não existe. | pre-commit (sempre), CI (job api) |
| `pip_audit_lock.py` | Exporta o `uv.lock` para um requirements temporário (sem os pacotes locais do workspace) e roda `pip-audit --strict` sobre ele. | pre-commit (quando o lockfile ou um pyproject muda), CI (security), `/security-check` |
| `dev.py` | Sobe tudo para usar o app num terminal só (`pnpm start:all`): abre o Docker Desktop se precisar, sobe o banco e espera ficar pronto, faz backup quando há migração nova num banco com dados (sem backup, só segue com um "sim"), aplica as migrações, sobe a API e, quando ela responde, o web; abre http://localhost:3000. Saída com prefixo `[api]`/`[web]`; caracteres que o terminal não escreve viram "?" (sem derrubar o repasse); Ctrl+C encerra os dois (a árvore de processos inteira no Windows). Recusa se já houver API na 8000 ou web na 3000. | Máquina de quem usa o app |
| `anonymize_note.py` | Anonimiza notas em PDF (de corretagem e de empréstimo) na máquina de quem usa, antes de compartilhar um modelo: só ficam os rótulos conhecidos e as letras C, V e D; o resto vira `X`, os dígitos são sorteados e as datas fixadas. Pede a senha do PDF sem eco e sem gravar. `uv run scripts/anonymize_note.py "<pasta>"` (dependência própria no cabeçalho, ambiente isolado). | Máquina de quem usa o app |
| `e2e/` | Testes de ponta a ponta com Playwright (entrar, importar, carteira, DARF) contra o ambiente de QA do `qa.sh`. Fora da CI; como rodar e o porquê em `e2e/README.md`. | Máquina de quem desenvolve, antes do PR |

Regras: sem dependências além das do grupo dev (as exceções são o cabeçalho próprio do `anonymize_note.py` e o Playwright dos testes de `e2e/`); subprocess só com argumentos fixos (por isso o ruff libera S603/S607 nesta pasta).
