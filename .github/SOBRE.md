# .github/: automação e convenções do GitHub

> Este arquivo se chama `SOBRE.md` e não `README.md` de propósito: o GitHub exibe `.github/README.md` no lugar do README da raiz na página do repositório.

| Item | Para que serve |
| --- | --- |
| `workflows` | Pipelines do GitHub Actions (CI, segurança, release). Detalhes em [workflows/README.md](workflows/README.md). |
| `CODEOWNERS` | Quem precisa aprovar PRs por caminho. Hoje usa o placeholder `@OWNER`; troque pelo seu usuário. As áreas críticas (motor fiscal, `core/`, `docs/fiscal/`, `.github/`) estão listadas à parte para exigir revisão explícita. |
| `dependabot.yml` | Atualizações automáticas, sempre **agrupadas** (um PR por ecossistema): Python (uv) e JS (pnpm) semanais; GitHub Actions e imagens Docker da API mensais, mantendo SHAs e digests fixados. **Não** propõe troca de versão do Python (minor/major da imagem `python`): isso exige mudar `requires-python`, `uv.lock` e CI juntos e é decisão de projeto. O TypeScript 7 (major) fica de fora até o typescript-eslint suportar: a subida automática para 7.0.2 quebrou o lint da CI em 2026-11-19. |
| `pull_request_template.md` | Checklist preenchido em todo PR: testes, isolamento entre usuários, ausência de PII, idempotência, `Decimal`, regras fiscais com fonte, segurança, documentação e UX. |

## Configurações do repositório (já aplicadas)

| Configuração | Valor | Efeito |
| --- | --- | --- |
| Visibilidade | público (desde 06/12/2026) | Qualquer pessoa vê o código e o histórico; dados reais nunca entram no repositório |
| Automatically delete head branches (`delete_branch_on_merge`) | ligado | A branch do PR é apagada no GitHub assim que o PR é mergeado na `main`; não ficam branches antigas acumuladas |

No clone local, `git config fetch.prune true` faz o `git fetch`/`git pull` remover as referências de branches apagadas no GitHub. A branch local você remove com `git branch -d <branch>` (ou a skill `commit-commands:clean_gone`, que apaga todas as locais cuja remota sumiu).

## Proteções recomendadas na `main` (configurar no GitHub)

- Exigir PR, com os checks `ci` e `security` passando.
- Bloquear force push e exclusão da branch.
- Squash merge como padrão (o histórico da `main` fica com um commit convencional por PR).
