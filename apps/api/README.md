# apps/api: API e motor de cálculo

Pacote Python `carteira-api` (import `carteira`), membro do workspace uv da raiz.

| Item | Para que serve |
| --- | --- |
| `src` | Código-fonte em *src layout*: `src/carteira/` (ver [src/carteira/README.md](src/carteira/README.md)). |
| `tests` | Testes pytest espelhando `src/` (ver [tests/README.md](tests/README.md)). |
| `alembic.ini` | Configuração do Alembic (sem URL nem senha; a URL vem do `.env`). |
| `migrations` | Migrações do banco ([README](migrations/README.md)). |
| `pyproject.toml` | Metadados do pacote e dependências de runtime (build com hatchling). Ferramentas e dependências de dev ficam no `pyproject.toml` da raiz. |
| `Dockerfile` | Imagem de produção em dois estágios, com `python:3.12-slim` e `uv` fixados por versão + digest: **build** instala dependências com uv a partir do `uv.lock` (sem dev) e com `UV_PYTHON_DOWNLOADS=never`, para falhar se o Python da imagem não bater com o `requires-python` (em vez de baixar outro interpretador que não iria para a imagem final); **runtime** aplica atualizações de segurança do Debian, roda como usuário sem root (uid 10001) e sobe o uvicorn na porta 8000. |

## Dependências de runtime e por quê

| Pacote | Uso |
| --- | --- |
| fastapi, uvicorn | Servidor HTTP e rotas |
| pydantic-settings | Configuração tipada lida do ambiente |
| sqlalchemy, alembic, psycopg | ORM, migrações e driver PostgreSQL |
| argon2-cffi | Hash de senha (Argon2id) |
| cryptography | Cifra de campos sensíveis (AES-256-GCM) |
| httpx | Chamadas a provedores externos |
| python-multipart | Upload de arquivos (`multipart/form-data`) |
| openpyxl, defusedxml | Planilhas XLSX da B3 e de Finanças, com XML protegido |
| pdfplumber (com pdfminer-six numa versão mínima fixada) | Texto das notas SINACOR em PDF, num processo separado (ADR 0017) |
| pyrage | Cifra do backup com age (chave pública) |
| segno | QR code do cadastro do 2FA |

## Rodar

```bash
uv sync                                          # na raiz
docker compose up -d db                          # PostgreSQL local
uv run alembic -c apps/api/alembic.ini upgrade head   # cria/atualiza as tabelas
uv run uvicorn carteira.api.main:app --reload    # http://localhost:8000/health
uv run pytest                                    # testes
```

## Camadas (regra de dependência)

```mermaid
flowchart LR
  api --> application --> domain
  adapters --> domain
  application --> adapters
```

`domain` não importa nada de fora (nem FastAPI, nem SQLAlchemy); ver `.claude/rules/python.md`.
