# Carteira Pessoal

Plataforma pessoal (e familiar) para controlar **todos os investimentos e as finanças** num só lugar:

- **Investimentos:** ações, FIIs/Fiagro, ETFs nacionais e internacionais, stocks, REITs, BDRs, Tesouro Direto, renda fixa e fundos (corretoras: XP, Rico, Nubank, Nomad).
- **Proventos automáticos:** recebidos e a receber, estimados dos anúncios públicos da B3 pela posição na data com; aluguel de ações pelas notas de empréstimo.
- **Imposto de renda:** apuração mensal por categoria, DARF, compensação de prejuízo, IRRF das notas de corretagem e relatório de IRPF (Bens e Direitos, rendimentos), com pacote para o contador.
- **Central financeira:** contas, cartões e faturas, importação de OFX e planilhas, categorias com regras, etiquetas, orçamento, previsões e saldo projetado de 12 meses.
- **Planejamento:** análise da carteira (rentabilidade contra índices, concentração, FGC), metas de patrimônio e renda passiva, número mágico, objetivos, simulador, agenda com arquivo de calendário e fechamento do mês.
- **Família:** cada pessoa com os dados isolados; uma carteira pode ser compartilhada só para ver com outra conta.

O que já foi entregue e o que falta: [docs/roadmap.md](docs/roadmap.md). O que cada tela faz: [docs/telas.md](docs/telas.md).

> Ferramenta de apoio. Os cálculos fiscais devem ser conferidos com um contador.

## Stack

| Camada | Tecnologia | Situação |
| --- | --- | --- |
| API e motor de cálculo | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 | instalado |
| Banco | PostgreSQL 16 (Docker) | instalado |
| Web | Next.js 16 (App Router), React 19, TypeScript, Tailwind 4 | instalado |
| Web: app instalável | Manifest e ícones (PWA), sem service worker nem cache offline | instalado |
| Web (próximos) | Notificações do PWA (dependem de HTTPS) | planejado |
| Qualidade | uv, pnpm, ruff, mypy strict, pytest + hypothesis (+ xdist na CI), Vitest, pre-commit; QA no navegador com Playwright + axe (skill `qa-browser`, só local) | instalado |
| Segurança | gitleaks, semgrep, pip-audit, pnpm audit, Trivy, OWASP ZAP | instalado (CI) |
| Segurança (app) | Argon2id, AES-256-GCM (envelope, chave por pessoa), TOTP, HMAC | instalado |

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

**No dia a dia, um comando só** (num terminal): `pnpm start:all`. Ele abre o Docker Desktop se precisar, sobe o banco, aplica as migrações, sobe a API e o web e abre **http://localhost:3000** (o app; a porta 8000 é só a API). Ctrl+C encerra tudo. Para usar de verdade (mais rápido e com as proteções de produção), `pnpm start:prod`: veja [docs/runbooks/production.md](docs/runbooks/production.md).

Verificação completa (a mesma do CI):

```bash
uv run pre-commit run --all-files && uv run pytest && pnpm test && pnpm build
```

## Testar agora

Com o banco, a API e a web rodando (comandos acima, incluindo `uv run alembic -c apps/api/alembic.ini upgrade head`), abra **http://localhost:3000**, clique em **Criar conta** (a primeira conta não precisa de configuração; para mais contas no local, `ALLOW_REGISTRATION=true` no `.env`) e vá em **Importar**:

1. Clique em **Baixe o modelo CSV**, preencha suas compras e vendas (uma por linha) ou use o Excel de Negociação da Área do Investidor B3 (Extratos → Negociação).
2. Arraste o arquivo para a área de envio.
3. Marque **Buscar cotações atuais** se quiser valor de mercado e rentabilidade (só os códigos dos ativos são enviados ao Yahoo Finance).
4. Veja a **Visão geral** (patrimônio, alocação, variações do dia) e **Posições** (tabela completa e vendas). O botão do olho esconde os números.

A carteira fica salva na sua conta: recarregar a página ou voltar outro dia mantém tudo. Reenviar o mesmo arquivo não duplica nada, e cada importação pode ser desfeita. Detalhes dos formatos em `apps/api/src/carteira/adapters/connectors/`.

## Estrutura

Cada pasta tem um README explicando seus arquivos. Comece por **[docs/CONTEXTO-RAPIDO.md](docs/CONTEXTO-RAPIDO.md)**; os fluxos, por área, estão em [docs/fluxos/](docs/fluxos/README.md).

| Pasta | Conteúdo |
| --- | --- |
| `apps` | Aplicações: `api` (Python) e `web` (Next.js) |
| `docs` | Fluxos, ADRs, regras fiscais, segurança, glossário, dados, runbooks, roadmap |
| `scripts` | Ferramentas do repositório (verificação de docs, audit de dependências, `start:all`, anonimizar notas) |
| `.claude` | Regras, skills, agentes, comandos e hooks do Claude Code ([.claude/README.md](.claude/README.md)) |
| `.github` | CI, segurança, release, Dependabot, templates ([.github/SOBRE.md](.github/SOBRE.md)) |
| `.vscode` | Configuração e extensões recomendadas do editor |

## Arquivos da raiz

| Arquivo | Para que serve |
| --- | --- |
| `CLAUDE.md` | Instruções carregadas pelo Claude Code em toda sessão (comandos, mapa, regras inegociáveis) |
| `pyproject.toml` | Raiz do workspace uv: dependências de dev e configuração de ruff, mypy, pytest, coverage e sqlfluff |
| `uv.lock` | Versões travadas das dependências Python (gerado pelo uv; não editar à mão) |
| `package.json` | Raiz do workspace pnpm: `start:all` (sobe banco, migrações, API e web: `scripts/dev.py`), `start:prod` (o mesmo em modo de produção) e scripts que repassam para `apps/web` (`dev:web`, `lint`, `typecheck`, `test`, `build`) |
| `pnpm-workspace.yaml` | Pacotes do workspace pnpm e dependências com build nativo ignorado |
| `pnpm-lock.yaml` | Versões travadas das dependências JS (gerado pelo pnpm) |
| `docker-compose.yml` | Stack local: PostgreSQL 16 só em `127.0.0.1` e a API no perfil `full` |
| `.dockerignore` | Mantém segredos, dados locais, prints, `.venv` e a web fora da imagem Docker |
| `.pre-commit-config.yaml` | Hooks de commit: higiene, gitleaks, ruff, mypy, pip-audit, sqlfluff, prettier, eslint, verificação de docs e Conventional Commits |
| `.env.example` | Todas as variáveis de ambiente, sem valores reais (copie para `.env`) |
| `.gitignore` | O que nunca vai para o git: segredos, dados locais, extratos, prints, builds e caches |
| `.gitattributes` | Normaliza fim de linha (LF) e marca binários |
| `.editorconfig` | Indentação, charset e fim de linha comuns a todos os editores |
| `.markdownlint.json` | Desliga regras do markdownlint que conflitam com o padrão do projeto (frontmatter no topo, tabelas compactas, rótulos em negrito) |
| `CHANGELOG.md` | Histórico de versões gerado automaticamente pelo release-please a partir dos commits (Conventional Commits), uma vez por semana; não editar à mão |
| `LICENSE` | Licença MIT |

## Como contribuir

1. Crie uma branch a partir da `main` (`feat/...`, `fix/...`); a `main` é protegida.
2. Teste antes do código para domínio e correções (TDD).
3. **Atualize a documentação da pasta que mudou** no mesmo commit; o pre-commit verifica.
4. Commits e título do PR em [Conventional Commits](https://www.conventionalcommits.org/), em português e com descrição detalhada (só o tipo e o escopo em inglês: `feat(positions): agrupa os ativos por classe`).
5. Abra o PR seguindo o template; o CI (lint, tipos, testes, docs e segurança) precisa passar.
6. Decisões de arquitetura viram ADR em `docs/adr/`.
7. Nunca inclua dados reais, PII ou segredos em código, testes ou commits.

Com o Claude Code: `/new-feature`, `/review`, `/commit`, `/security-check` e `/tax-check` (ver [CLAUDE.md](CLAUDE.md)).

## Roadmap

Veja [docs/roadmap.md](docs/roadmap.md).

## Licença

MIT. Veja [LICENSE](LICENSE).
