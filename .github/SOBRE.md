# .github/: automação e convenções do GitHub

> Este arquivo se chama `SOBRE.md` e não `README.md` de propósito: o GitHub exibe `.github/README.md` no lugar do README da raiz na página do repositório.

| Item | Para que serve |
|---|---|
| `workflows` | Pipelines do GitHub Actions (CI, segurança, release). Detalhes em [workflows/README.md](workflows/README.md). |
| `CODEOWNERS` | Quem precisa aprovar PRs por caminho. Hoje usa o placeholder `@OWNER`; troque pelo seu usuário. As áreas críticas (motor fiscal, `core/`, `docs/fiscal/`, `.github/`) estão listadas à parte para exigir revisão explícita. |
| `dependabot.yml` | Atualizações automáticas: dependências Python (uv) e JS (npm/pnpm) semanais e agrupadas; GitHub Actions e imagem Docker da API mensais. Mantém os SHAs fixados das actions atualizados. |
| `pull_request_template.md` | Checklist preenchido em todo PR: testes, isolamento entre usuários, ausência de PII, idempotência, `Decimal`, regras fiscais com fonte, segurança, documentação e UX. |

## Proteções recomendadas na `main` (configurar no GitHub)

- Exigir PR, com os checks `ci` e `security` passando.
- Bloquear force push e exclusão da branch.
- Squash merge como padrão (o histórico da `main` fica com um commit convencional por PR).
