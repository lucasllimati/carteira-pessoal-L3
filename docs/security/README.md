# docs/security: segurança

| Arquivo           | Conteúdo                                                                                                                                                     |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `threat-model.md` | Modelo de ameaças STRIDE: ativos protegidos, fronteiras de confiança (diagrama), ameaças × mitigações, riscos aceitos e histórico das revisões de segurança. |

## Onde a segurança é verificada

| Momento                                       | Verificação                                                                                                                      |
| --------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Edição com Claude                             | `permissions.deny` bloqueia leitura de segredos e comandos destrutivos                                                           |
| Commit (pre-commit)                           | gitleaks, ruff `S` (bandit), detect-private-key, `no-commit-to-branch` (nada direto na `main`), pip-audit quando o lockfile muda |
| PR (CI `security.yml`)                        | gitleaks, pip-audit, pnpm audit, semgrep, Trivy na imagem (com smoke test)                                                       |
| GitHub (repositório público desde 06/12/2026) | secret scanning e push protection, regra contra force push e exclusão da `main`, `CODEOWNERS`, checkouts sem credenciais         |
| Semanal                                       | OWASP ZAP baseline (DAST)                                                                                                        |
| Antes do PR                                   | `/security-check` e agente `security-auditor`                                                                                    |
| Marcos                                        | `/security-review` + `claude-security` (varredura completa)                                                                      |

Achado **crítico ou alto bloqueia o merge** até ser corrigido.
