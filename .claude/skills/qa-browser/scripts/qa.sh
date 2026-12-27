#!/usr/bin/env bash
# Ambiente de QA no navegador, isolado do .env do projeto.
#
#   qa.sh db      sobe (ou reaproveita) o Postgres de demonstração e aplica as migrações
#   qa.sh build   gera o build de produção da web apontando para a API de QA
#   qa.sh api     roda a API em primeiro plano (use em segundo plano no Claude Code)
#   qa.sh web     roda a web já construída em primeiro plano (idem)
#   qa.sh stop    derruba a API e a web de QA (as portas abaixo)
#   qa.sh status  mostra o que está de pé
#
# Nunca lê o .env: a API roda com o diretório de trabalho em $QA_DIR, e o
# Settings só procura `.env` no diretório atual. Chave mestra e segredo de sessão
# são de demonstração, gerados em $QA_DIR na primeira vez.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
QA_DIR="${QA_DIR:-${TMPDIR:-${TEMP:-/tmp}}/carteira-qa}"
QA_API_PORT="${QA_API_PORT:-8005}"
QA_WEB_PORT="${QA_WEB_PORT:-3029}"
QA_DB_PORT="${QA_DB_PORT:-55432}"
QA_DB_CONTAINER="${QA_DB_CONTAINER:-carteira-qa-db}"
mkdir -p "$QA_DIR"

qa_env() {
  if [ ! -f "$QA_DIR/master_key.txt" ]; then
    python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())" \
      > "$QA_DIR/master_key.txt"
  fi
  export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT="$QA_DB_PORT" POSTGRES_DB=demo
  export POSTGRES_USER=demo POSTGRES_PASSWORD=demo-only-local
  APP_MASTER_KEY="$(cat "$QA_DIR/master_key.txt")"
  export APP_MASTER_KEY
  export APP_SESSION_SECRET="qa-session-secret-only-for-local-demo-0123456789"
  export ALLOW_REGISTRATION=true BENCHMARKS_ENABLED="${BENCHMARKS_ENABLED:-false}"
}

port_pids() {
  netstat -ano 2>/dev/null | grep -E "127\.0\.0\.1:$1 .*LISTEN" | awk '{print $NF}' | sort -u
}

case "${1:-}" in
  db)
    if ! docker info >/dev/null 2>&1; then
      echo "Docker não está rodando (ou está pausado). Peça para a pessoa ligar." >&2
      exit 1
    fi
    if ! docker ps -a --format '{{.Names}}' | grep -qx "$QA_DB_CONTAINER"; then
      docker run -d --name "$QA_DB_CONTAINER" -e POSTGRES_USER=demo \
        -e POSTGRES_PASSWORD=demo-only-local -e POSTGRES_DB=demo \
        -p "127.0.0.1:$QA_DB_PORT:5432" postgres:16-alpine >/dev/null
    else
      docker start "$QA_DB_CONTAINER" >/dev/null
    fi
    for _ in $(seq 1 30); do
      docker exec "$QA_DB_CONTAINER" pg_isready -U demo -q && break
      sleep 1
    done
    qa_env
    cd "$QA_DIR"
    uv run --project "$REPO" alembic -c "$REPO/apps/api/alembic.ini" upgrade head
    ;;
  build)
    cd "$REPO"
    API_URL="http://127.0.0.1:$QA_API_PORT" pnpm build
    ;;
  api)
    qa_env
    cd "$QA_DIR"
    exec uv run --project "$REPO" uvicorn carteira.api.main:app \
      --timeout-keep-alive 75 \
      --host 127.0.0.1 --port "$QA_API_PORT"
    ;;
  web)
    cd "$REPO/apps/web"
    API_URL="http://127.0.0.1:$QA_API_PORT" exec pnpm exec next start \
      -H 127.0.0.1 -p "$QA_WEB_PORT"
    ;;
  stop)
    for port in "$QA_API_PORT" "$QA_WEB_PORT"; do
      for pid in $(port_pids "$port"); do
        # PID do Windows: taskkill sem conversão de caminho do Git Bash (/F não vira C:/F).
        MSYS_NO_PATHCONV=1 taskkill /F /T /PID "$pid" >/dev/null 2>&1 || kill "$pid" 2>/dev/null || true
      done
    done
    ;;
  status)
    docker ps --filter "name=$QA_DB_CONTAINER" --format '{{.Names}} {{.Status}}' || true
    for port in "$QA_API_PORT" "$QA_WEB_PORT"; do
      if [ -n "$(port_pids "$port")" ]; then echo "porta $port: de pé"; else echo "porta $port: livre"; fi
    done
    ;;
  *)
    sed -n '2,12p' "$0"
    exit 2
    ;;
esac
