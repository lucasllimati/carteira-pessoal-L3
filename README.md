# Carteira Pessoal

Plataforma pessoal (e familiar) para controlar **todos os investimentos e as finanças** num só lugar:

- **Investimentos:** ações, FIIs/Fiagro, ETFs nacionais e internacionais, stocks, REITs, BDRs, Tesouro Direto, renda fixa e fundos.
- **Proventos automáticos:** recebidos e a receber, calculados a partir da posição na data-com.
- **Imposto de renda:** apuração mensal por categoria, DARF, compensação de prejuízo e relatório de IRPF (Bens e Direitos, rendimentos).
- **Central financeira:** contas, cartões, importação de OFX, categorização de gastos, orçamento e fluxo de caixa.

> Ferramenta de apoio. Os cálculos fiscais devem ser conferidos com um contador.

## Stack

| Camada | Tecnologia |
|---|---|
| API e motor de cálculo | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 |
| Banco | PostgreSQL 16 |
| Web | Next.js 16 (App Router, PWA), React 19, TypeScript, Tailwind 4, shadcn/ui |
| Qualidade | uv, pnpm, ruff, mypy strict, pytest + hypothesis, Vitest, Playwright, pre-commit |
| Segurança | Argon2id, AES-256-GCM (envelope), gitleaks, semgrep, pip-audit, Trivy, OWASP ZAP |

Os motivos de cada escolha estão em [docs/adr/0001-estrutura-inicial.md](docs/adr/0001-estrutura-inicial.md).

## Setup

Pré-requisitos: Python 3.12, [uv](https://docs.astral.sh/uv/), Node 24, pnpm 10 e Docker.

```bash
uv sync                       # dependências Python (API + dev)
pnpm install                  # dependências web
uv run pre-commit install     # hooks de commit
cp .env.example .env          # preencha localmente; nunca versione
docker compose up -d db       # PostgreSQL local (só em 127.0.0.1)

uv run uvicorn carteira.api.main:app --reload   # API em http://localhost:8000
pnpm dev:web                                     # Web em http://localhost:3000
```

Verificação completa (mesma do CI):

```bash
uv run pre-commit run --all-files && uv run pytest && pnpm test && pnpm build
```

## Estrutura

```
apps/
  api/        API + domínio (Python)
  web/        Frontend (Next.js)
docs/         ADRs, regras fiscais, segurança, glossário, dados, runbooks
.claude/      regras, skills, agentes e comandos para o Claude Code
.github/      CI, segurança, release, templates
```

## Como contribuir

1. Crie uma branch a partir da `main` (`feat/...`, `fix/...`); a `main` é protegida.
2. Teste antes do código para domínio e correções (TDD).
3. Commits em [Conventional Commits](https://www.conventionalcommits.org/), com descrição detalhada.
4. Abra o PR seguindo o template; o CI (lint, tipos, testes e segurança) precisa passar.
5. Decisões de arquitetura viram ADR em `docs/adr/`.
6. Nunca inclua dados reais, PII ou segredos em código, testes ou commits.

Com o Claude Code: `/new-feature`, `/review`, `/commit`, `/security-check` e `/tax-check` (ver [CLAUDE.md](CLAUDE.md)).

## Roadmap

Veja [docs/roadmap.md](docs/roadmap.md).

## Licença

MIT. Veja [LICENSE](LICENSE).
