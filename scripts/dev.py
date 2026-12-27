"""Sobe tudo para usar o app, num terminal só: `pnpm start:all` ou `pnpm start:prod`.

1. Docker no ar (abre o Docker Desktop se precisar) e o banco (`docker compose up -d db`).
2. Migrações (`alembic upgrade head`): banco sempre na versão do código. Havendo migração
   nova num banco com dados, faz o backup antes; sem backup, só segue se você disser "sim".
3. API (uvicorn, recarrega ao editar) e, **só depois que ela responde**, o web (next dev).
4. Abre http://localhost:3000 no navegador (`--no-browser` não abre).

`start:prod` (`--prod`) é o modo para usar de verdade (docs/runbooks/production.md): monta o
web antes de mexer no banco, liga `APP_ENV=prod` só nos processos que abre (sem `/docs`,
cookie `Secure`, conta nova só com convite), não recarrega ao editar e religa o que cair.

Saída das duas com prefixo `[api]`/`[web]`. Ctrl+C encerra API e web (o banco continua
no Docker; `docker compose stop db` para parar).
"""

import argparse
import io
import json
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
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_HEALTH = "http://127.0.0.1:8000/health"
WEB_URL = "http://localhost:3000"
WINDOWS = os.name == "nt"
OK_STATUS = range(200, 500)  # respondeu (mesmo 404): o servidor está no ar
RESTARTS = 5  # em produção, quantas vezes cada serviço é religado antes de desistir
RESTART_WAIT = 5  # segundos

type Commands = dict[str, list[str]]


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


def check_settings(uv: str, env: Mapping[str, str]) -> None:
    """Chave fraca é recusada antes de o banco ser tocado, não só quando a API sobe."""
    code = "from carteira.core.config import get_settings; get_settings()"
    done = subprocess.run([uv, "run", "python", "-c", code], cwd=ROOT, env=dict(env), check=False)
    if done.returncode != 0:
        say("O .env não serve para produção (veja acima). Nada foi alterado no banco.")
        raise SystemExit(1)


def service_runs(query: str) -> bool:
    """Pela saída de `sc query`: o estado 4 é "em execução" em qualquer idioma."""
    return re.search(r":\s*4\s", query) is not None


def funnel_shares(status: str) -> bool:
    """Pela saída de `tailscale funnel status --json`: há endereço aberto para a internet."""
    try:
        found = json.loads(status or "{}")
    except ValueError:
        return False
    allowed = found.get("AllowFunnel") if isinstance(found, dict) else None
    return isinstance(allowed, dict) and any(allowed.values())


def funnel_is_on() -> bool:
    """O Funnel ligado com `--bg` volta sozinho ao ligar o computador."""
    tailscale = shutil.which("tailscale")
    if tailscale is None:
        return False
    try:
        found = subprocess.run(
            [tailscale, "funnel", "status", "--json"],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return found.returncode == 0 and funnel_shares(found.stdout)


def tunnel_is_on() -> bool:
    """Há um endereço público apontando para cá: Tailscale Funnel ou `cloudflared`."""
    return funnel_is_on() or cloudflared_is_on()


def cloudflared_is_on() -> bool:
    """O `cloudflared` como serviço do Windows volta sozinho ao ligar o computador."""
    sc = shutil.which("sc.exe") if WINDOWS else None
    if sc is None:
        return False
    found = subprocess.run(
        [sc, "query", "cloudflared"], capture_output=True, text=True, errors="replace", check=False
    )
    return found.returncode == 0 and service_runs(found.stdout)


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
    # O papel sem superusuário que a API usa (production.md); sem ele no .env, não faz nada.
    role = subprocess.run(
        [uv, "run", "python", "-m", "carteira.admin", "db-role", "--if-configured"],
        cwd=ROOT,
        check=False,
    )
    if role.returncode != 0:
        say("Não deu para preparar o papel do banco (veja acima).")
        raise SystemExit(1)


def commands(uv: str, pnpm: str, *, prod: bool) -> Commands:
    """Como subir a API e o web em cada modo; os dois só escutam neste computador."""
    api = [uv, "run", "uvicorn", "carteira.api.main:app", "--host", "127.0.0.1"]
    # O Next reaproveita a conexão: no padrão (5 s) a API a fecha entre um clique e outro, e o
    # pedido que chega nesse instante vira erro 500.
    api += ["--timeout-keep-alive", "75"]
    if not prod:
        return {"api": [*api, "--reload"], "web": [pnpm, "dev:web"]}
    # Sem confiar no X-Forwarded-For, que qualquer um escreve: atrás do túnel, o IP vem de
    # `TRUST_CLOUDFLARE_IP` ou `TRUST_TAILSCALE_IP` (api/deps.py::client_ip).
    return {
        "api": [*api, "--no-proxy-headers", "--no-server-header"],
        "web": [pnpm, "--filter", "@carteira/web", "start"],
    }


def environment(base: Mapping[str, str], *, prod: bool) -> dict[str, str]:
    """O `APP_ENV` do terminal vence o do `.env`: o modo escolhido é o que vale."""
    if not prod:
        return dict(base)
    # O registro em arquivo tem rotação (R13); quem define APP_LOG_FILE no terminal escolhe outro.
    return {"APP_LOG_FILE": str(ROOT / "logs" / "api.log"), **base, "APP_ENV": "prod"}


def build_web(pnpm: str) -> None:
    say("Montando o web para produção (pode levar um minuto)...")
    if subprocess.run([pnpm, "build"], cwd=ROOT, check=False).returncode != 0:
        say("O web não montou (veja acima). Nada foi alterado no banco.")
        raise SystemExit(1)


def start(name: str, args: list[str], env: Mapping[str, str]) -> subprocess.Popen[str]:
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0
    process = subprocess.Popen(
        args,
        cwd=ROOT,
        env=dict(env),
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


def supervise(
    running: dict[str, subprocess.Popen[str]],
    restart: Callable[[str], subprocess.Popen[str]],
    *,
    restarts: int,
    pause: Callable[[float], None] = time.sleep,
) -> None:
    """Espera enquanto os serviços vivem; volta quando um cai e não pode mais ser religado."""
    left = dict.fromkeys(running, restarts)
    while True:
        for name, process in list(running.items()):
            if process.poll() is None:
                continue
            if left[name] <= 0:
                return
            left[name] -= 1
            say(f"O serviço '{name}' parou. Religando em {RESTART_WAIT} s...")
            pause(RESTART_WAIT)
            running[name] = restart(name)
        pause(1)


def options(args: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sobe o banco, a API e o web.")
    parser.add_argument("--prod", action="store_true", help="modo de produção, neste computador")
    parser.add_argument("--no-browser", action="store_true", help="não abre o navegador")
    return parser.parse_args(args)


def prepare(docker: str, uv: str, pnpm: str, env: Mapping[str, str], *, prod: bool) -> None:
    """Em produção, o `.env` e o web vêm antes: se falharem, o banco nem é tocado."""
    if prod:
        check_settings(uv, env)
        build_web(pnpm)
    ensure_docker(docker)
    ensure_database(docker)
    backup_before_migrating(uv)
    migrate(uv)


def blocked(*, prod: bool) -> str | None:
    """Por que não dá para subir agora; `None` = pode."""
    for url, what in ((API_HEALTH, "uma API na porta 8000"), (WEB_URL, "um web na porta 3000")):
        if answers(url):
            return f"Já tem {what} rodando (outro terminal?). Feche-o e rode de novo."
    if os.environ.get("CARTEIRA_DATABASE_URL"):
        # A migração iria para esse banco e o backup para o do compose.
        return "Há CARTEIRA_DATABASE_URL neste terminal. Remova a variável e rode de novo."
    if not prod and tunnel_is_on():
        return (
            "O endereço público (Tailscale Funnel ou Cloudflare) está ligado e publicaria o "
            "modo de desenvolvimento. Use `pnpm start:prod` ou feche o endereço "
            "(docs/runbooks/production.md)."
        )
    return None


def main() -> int:
    chosen = options()
    # Saída redirecionada no Windows usa cp1252: um "▲" do web derrubaria o repasse (e o
    # web travaria com o cano cheio). O que não couber vira "?".
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    docker, uv, pnpm = tool("docker"), tool("uv"), tool("pnpm")
    reason = blocked(prod=chosen.prod)
    if reason is not None:
        say(reason)
        return 1
    env = environment(os.environ, prod=chosen.prod)
    prepare(docker, uv, pnpm, env, prod=chosen.prod)
    how = commands(uv, pnpm, prod=chosen.prod)
    running: dict[str, subprocess.Popen[str]] = {}
    try:
        say("Subindo a API em http://127.0.0.1:8000 ...")
        api = running["api"] = start("api", how["api"], env)
        if not wait(lambda: answers(API_HEALTH) or api.poll() is not None, 90) or api.poll():
            say("A API não subiu (veja as linhas [api] acima).")
            return 1
        say("Subindo o web...")
        web = running["web"] = start("web", how["web"], env)
        if wait(lambda: answers(WEB_URL) or web.poll() is not None, 120) and web.poll() is None:
            say(f"Pronto: {WEB_URL} (Ctrl+C para encerrar)")
            if not chosen.no_browser:
                webbrowser.open(WEB_URL)
        supervise(
            running,
            lambda name: start(name, how[name], env),
            restarts=RESTARTS if chosen.prod else 0,
        )
    except KeyboardInterrupt:
        say("Encerrando API e web...")
        return 0
    else:
        say("Um dos serviços parou (veja acima). Encerrando o outro.")
        return 1
    finally:
        for process in running.values():
            stop(process)


if __name__ == "__main__":
    sys.exit(main())
