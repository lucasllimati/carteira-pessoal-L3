# syntax=docker/dockerfile:1
# Imagens fixadas por versão + digest. O Python fica na versão do projeto
# (requires-python); o Dependabot só propõe novos digests da 3.12, nunca troca
# de versão (ver .github/dependabot.yml).
FROM python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff /uv /bin/uv
WORKDIR /app
# UV_PYTHON_DOWNLOADS=never: se o Python da imagem não satisfizer requires-python,
# o build falha em vez de baixar outro interpretador que não iria para a imagem final.
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
COPY apps/api ./apps/api
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b
# Aplica as correções de segurança do Debian publicadas depois da imagem base
# (ex.: zlib1g CVE-2026-76844/85091 apontadas pelo Trivy) e cria usuário sem root.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build --chown=app:app /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
CMD ["uvicorn", "carteira.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
