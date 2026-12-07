# .github/workflows/: pipelines do GitHub Actions

| Arquivo | Quando roda | Jobs | Bloqueia merge? |
| --- | --- | --- | --- |
| `ci.yml` | Todo PR (menos os só de documentação: `*.md` e `docs/`, mas `.claude/` sempre roda), segunda 06h BRT na `main` e à mão (`workflow_dispatch`); só o PR cancela a execução anterior | **api**: ruff, format, mypy, pytest em paralelo (`-n auto`, um PostgreSQL por processo) + cobertura (≥ 80%), verificação de documentação. **web**: prettier, eslint, typecheck, vitest, build. **commits** (só PR): valida cada mensagem em Conventional Commits, ignorando merges | Não: não há regra exigindo checks (o PR do release-please não dispara workflows e ficaria travado); a falha avisa, a disciplina é manual |
| `security.yml` | Todo PR, segunda 06h BRT e à mão; no push na `main`, **só o gitleaks** (os outros jobs são pulados); só o PR cancela a execução anterior | **gitleaks** (histórico inteiro); **dependency audit** (`scripts/pip_audit_lock.py` + `pnpm audit --audit-level high`); **semgrep** (python, typescript, secrets, OWASP Top 10); **docker build + trivy** (build, *smoke test* que importa a aplicação dentro da imagem final e Trivy, que falha em HIGH/CRITICAL com correção disponível); **owasp zap baseline** (DAST, só no agendamento) | Não (idem) |
| `release.yml` | Push na `main` | **release-please**: abre/atualiza o PR de release com changelog e versão a partir dos commits | Não |

## Políticas

- **Actions fixadas por SHA de commit**, com a versão em comentário (`uses: org/action@<sha> # vX.Y.Z`). Tags podem ser movidas ou apagadas (aconteceu com `aquasecurity/trivy-action`, GHSA-69fq-xp46-6x23). O Dependabot propõe as atualizações.
  - Em tags **anotadas** o SHA da tag não é o do commit: use o valor desreferenciado, `git ls-remote https://github.com/<org>/<action> 'refs/tags/<tag>^{}'`.
- **Imagens de container fixadas por versão + digest** (ex.: `semgrep/semgrep:1.184.0@sha256:...`).
- **Checkout sem credenciais:** todo `actions/checkout` usa `persist-credentials: false`, para o token não ficar no `.git/config` enquanto rodam instalação e testes.
- **Permissões mínimas:** `contents: read` por padrão; só o job gitleaks recebe `pull-requests: read` e só o release recebe escrita.
- Nada de `pull_request_target` nem de interpolar texto controlado por terceiros (título/branch do PR) em `run:`.
- Ferramentas instaladas no CI têm versão fixa (ex.: `conventional-pre-commit==4.5.0`).

## Minutos e e-mails

- **Repositório público desde 06/12/2026:** os runners padrão do GitHub não têm cota nem custo. Antes, privado no plano gratuito, eram 2.000 minutos por mês, que acabaram em 28/11 e de novo em 06/12/2026 (o pytest da API era metade do consumo; agora roda em paralelo, com hash de senha barato só nos testes).
- CI e segurança não rodam de novo no push para a `main` (o PR já validou o mesmo código), exceto o gitleaks. O que entrar direto na `main` (sem PR) é testado na execução semanal ou com `gh workflow run ci`.
- O GitHub só manda e-mail de workflow que **falha** (padrão em *Settings → Notifications → Actions*). Com a CI verde, os e-mails param; para nunca recebê-los, desmarque "Email" ali.
- Consumo do mês: *Settings → Billing and licensing → Usage*, ou `gh api /users/<conta>/settings/billing/usage`.

## Pré-requisitos no GitHub (Settings)

- **Secret scanning e push protection** (*Settings → Code security*): ligados em 06/12/2026. O push protection recusa um push que traga um token conhecido; o gitleaks continua como segunda camada.
- **Sem regra exigindo checks no merge:** o PR do release-please é aberto pelo `GITHUB_TOKEN` e não dispara workflows, então ficaria travado esperando checks que nunca rodam.
- **release.yml** precisa de *Settings → Actions → General → Workflow permissions → "Allow GitHub Actions to create and approve pull requests"* ligado. Sem isso o job falha com `GitHub Actions is not permitted to create or approve pull requests` (aconteceu em todos os pushes na `main` até 13/11/2026). É uma permissão a mais para o `GITHUB_TOKEN`: liga-se de forma consciente, pelo dono do repositório.
- Merges devem ser **squash** com título em Conventional Commits. Merge commits (`Merge pull request #N ...`) não seguem o padrão; o release-please os ignora com o aviso `unexpected token`, e eles não entram no changelog.

## Como investigar uma falha

```bash
gh run list --limit 5
gh run view <id> --log-failed
```

Ao mudar um workflow, atualize esta tabela.
