# .github/workflows/: pipelines do GitHub Actions

| Arquivo | Quando roda | Jobs | Bloqueia merge? |
|---|---|---|---|
| `ci.yml` | Todo PR e push na `main` | **api**: ruff, format, mypy, pytest + cobertura (≥ 80%), verificação de documentação. **web**: prettier, eslint, typecheck, vitest, build. **commits** (só PR): valida cada mensagem em Conventional Commits, ignorando merges | Sim |
| `security.yml` | Todo PR, push na `main` e segunda 06h BRT | **gitleaks** (histórico inteiro); **dependency audit** (`scripts/pip_audit_lock.py` + `pnpm audit --audit-level high`); **semgrep** (python, typescript, secrets, OWASP Top 10); **docker build + trivy** (build, *smoke test* que importa a aplicação dentro da imagem final e Trivy, que falha em HIGH/CRITICAL com correção disponível); **owasp zap baseline** (DAST, só no agendamento) | Sim |
| `release.yml` | Push na `main` | **release-please**: abre/atualiza o PR de release com changelog e versão a partir dos commits | Não |

## Políticas

- **Actions fixadas por SHA de commit**, com a versão em comentário (`uses: org/action@<sha> # vX.Y.Z`). Tags podem ser movidas ou apagadas (aconteceu com `aquasecurity/trivy-action`, GHSA-69fq-xp46-6x23). O Dependabot propõe as atualizações.
  - Em tags **anotadas** o SHA da tag não é o do commit: use o valor desreferenciado, `git ls-remote https://github.com/<org>/<action> 'refs/tags/<tag>^{}'`.
- **Imagens de container fixadas por versão + digest** (ex.: `semgrep/semgrep:1.184.0@sha256:...`).
- **Permissões mínimas:** `contents: read` por padrão; só o job gitleaks recebe `pull-requests: read` e só o release recebe escrita.
- Nada de `pull_request_target` nem de interpolar texto controlado por terceiros (título/branch do PR) em `run:`.
- Ferramentas instaladas no CI têm versão fixa (ex.: `conventional-pre-commit==4.5.0`).

## Como investigar uma falha

```bash
gh run list --limit 5
gh run view <id> --log-failed
```

Ao mudar um workflow, atualize esta tabela.
