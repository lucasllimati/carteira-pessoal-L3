"""Sobe tudo para usar o app no dia a dia, num terminal só: `pnpm start:all`.

1. Docker no ar (abre o Docker Desktop se precisar) e o banco (`docker compose up -d db`).
2. Migrações (`alembic upgrade head`): banco sempre na versão do código. Havendo migração
   nova num banco com dados, faz o backup antes; sem backup, só segue se você disser "sim".
3. API (uvicorn, recarrega ao editar) e, **só depois que ela responde**, o web (next dev).
4. Abre http://localhost:3000 no navegador.

Saída das duas com prefixo `[api]`/`[web]`. Ctrl+C encerra API e web (o banco continua
no Docker; `docker compose stop db` para parar).
"""

import io
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_HEALTH = "http://127.0.0.1:8000/health"
WEB_URL = "http://localhost:3000"
WINDOWS = os.name == "nt"
OK_STATUS = range(200, 500)  # respondeu (mesmo 404): o servidor está no ar


def say(message: str) -> None:
    print(f"[dev] {message}", flush=True)


def tool(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        say(f"Não achei o comando '{name}'. Instale-o e tente de novo.")
        raise SystemExit(1)
    return found


def quiet(*args: str) -> bool:
    return subprocess.run(list(args), cwd=ROOT, capture_output=True, check=False).returncode == 0


def wait(check: Callable[[], bool], seconds: int) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(1)
    return False


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:  # noqa: S310 - localhost fixo
            return response.status in OK_STATUS
    except (urllib.error.URLError, OSError):
        return False


def ensure_docker(docker: str) -> None:
    if quiet(docker, "info"):
        return
    say("Docker parado: abrindo o Docker Desktop (pode levar um minuto)...")
    quiet(docker, "desktop", "start")
    if not wait(lambda: quiet(docker, "info"), 120):
        say("O Docker não respondeu. Abra o Docker Desktop e rode de novo.")
        raise SystemExit(1)


def ensure_database(docker: str) -> None:
    say("Subindo o banco...")
    if not quiet(docker, "compose", "up", "-d", "db"):
        say(
            "Não consegui subir o banco (docker compose up -d db). Veja o .env (POSTGRES_PASSWORD)."
        )
        raise SystemExit(1)
    healthy = wait(
        lambda: quiet(
            docker, "compose", "exec", "-T", "db", "sh", "-c", 'pg_isready -U "$POSTGRES_USER"'
        ),
        60,
    )
    if not healthy:
        say("O banco não ficou pronto a tempo.")
        raise SystemExit(1)


def needs_backup(current: str) -> bool:
    """Pela saída de `alembic current`: há revisão aplicada que não é a última do código.
    Sem revisão, o banco é novo e não há o que perder."""
    applied = re.findall(r"^[0-9a-f]{4,}\b.*$", current, flags=re.MULTILINE)
    return any("(head)" not in line for line in applied)


def may_migrate(*, backed_up: bool, ask: Callable[[str], str]) -> bool:
    if backed_up:
        return True
    try:
        answer = ask('[dev] Continuar SEM backup? Digite "sim" para migrar assim mesmo: ')
    except EOFError:
        return False
    return answer.strip().lower() == "sim"


def backup_before_migrating(uv: str) -> None:
    current = subprocess.run(
        [uv, "run", "alembic", "-c", "apps/api/alembic.ini", "current"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    # Sem saber a revisão (falha no comando), trata como pendente.
    if current.returncode == 0 and not needs_backup(current.stdout):
        return
    say("Há migrações a aplicar: fazendo backup do banco antes...")
    done = subprocess.run(
        [uv, "run", "python", "-m", "carteira.admin", "backup", "--keep-all"], cwd=ROOT, check=False
    )
    if not may_migrate(backed_up=done.returncode == 0, ask=input):
        say("Nada foi alterado. Configure o backup (docs/runbooks/backup-restore.md).")
        raise SystemExit(1)


def migrate(uv: str) -> None:
    say("Aplicando as migrações...")
    done = subprocess.run(
        [uv, "run", "alembic", "-c", "apps/api/alembic.ini", "upgrade", "head"],
        cwd=ROOT,
        check=False,
    )
    if done.returncode != 0:
        say("As migrações falharam (veja acima).")
        raise SystemExit(1)


def start(name: str, args: list[str]) -> subprocess.Popen[str]:
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0
    process = subprocess.Popen(
        args,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=flags,
        start_new_session=not WINDOWS,
    )

    def relay() -> None:
        if process.stdout is None:
            return
        for line in process.stdout:
            print(f"[{name}] {line}", end="", flush=True)

    threading.Thread(target=relay, daemon=True).start()
    return process


def stop(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    if WINDOWS:
        # `uv run`/`pnpm` abrem filhos: derruba a árvore inteira, não só o processo de cima.
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False
        )
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def main() -> int:
    # Saída redirecionada no Windows usa cp1252: um "▲" do web derrubaria o repasse (e o
    # web travaria com o cano cheio). O que não couber vira "?".
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    docker, uv, pnpm = tool("docker"), tool("uv"), tool("pnpm")
    for url, what in ((API_HEALTH, "uma API na porta 8000"), (WEB_URL, "um web na porta 3000")):
        if answers(url):
            say(f"Já tem {what} rodando (outro terminal?). Feche-o e rode de novo.")
            return 1
    if os.environ.get("CARTEIRA_DATABASE_URL"):
        # A migração iria para esse banco e o backup para o do compose.
        say("Há CARTEIRA_DATABASE_URL neste terminal. Remova a variável e rode de novo.")
        return 1
    ensure_docker(docker)
    ensure_database(docker)
    backup_before_migrating(uv)
    migrate(uv)
    running: list[subprocess.Popen[str]] = []
    try:
        say("Subindo a API em http://127.0.0.1:8000 ...")
        api = start("api", [uv, "run", "uvicorn", "carteira.api.main:app", "--reload"])
        running.append(api)
        if not wait(lambda: answers(API_HEALTH) or api.poll() is not None, 90) or api.poll():
            say("A API não subiu (veja as linhas [api] acima).")
            return 1
        say("Subindo o web...")
        web = start("web", [pnpm, "dev:web"])
        running.append(web)
        if wait(lambda: answers(WEB_URL) or web.poll() is not None, 120) and web.poll() is None:
            say(f"Pronto: {WEB_URL} (Ctrl+C para encerrar)")
            webbrowser.open(WEB_URL)
        while all(process.poll() is None for process in running):
            time.sleep(1)
    except KeyboardInterrupt:
        say("Encerrando API e web...")
        return 0
    else:
        say("Um dos serviços parou (veja acima). Encerrando o outro.")
        return 1
    finally:
        for process in running:
            stop(process)


if __name__ == "__main__":
    sys.exit(main())
