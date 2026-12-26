"""Abre e fecha o app para o celular, pelo Tailscale: `pnpm remote:check` e companhia.

- `check`: só confere, sem mudar nada.
- `private`: endereço `https://...ts.net` que abre **só nos seus aparelhos** com o Tailscale.
- `public`: o mesmo endereço para qualquer pessoa da internet (Tailscale Funnel).
- `off`: fecha os dois.

Antes de abrir, confere o que protege o app (docs/runbooks/production.md); o público exige tudo.
Depois de abrir, visita o endereço e **fecha sozinho** se ele mostrar o que não devia. Nunca
imprime senha nem chave: das configurações, só diz o que falta.
"""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

from carteira.core.config import Settings

WEB_PORT = 3000
PORTS = {3000: "o site", 8000: "a API", 5432: "o banco"}
BACKUP_DAYS = 7
DAY = 86_400
SAFE_HEADERS = ("content-security-policy", "strict-transport-security", "x-frame-options")
MANUAL = (
    "BitLocker ligado neste computador, com a chave de recuperação guardada fora dele.",
    "Verificação em duas etapas na conta do Tailscale: quem a controla, controla o endereço.",
    "Um backup restaurado como teste (docs/runbooks/backup-restore.md).",
)


@dataclass(frozen=True, slots=True)
class Check:
    ok: bool
    text: str
    """O que foi conferido."""
    fix: str = ""
    """O que fazer quando falha."""
    public_only: bool = False
    """Impede só o endereço público; no privado, é um aviso."""


def say(message: str) -> None:
    print(message, flush=True)


def find_tailscale() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    # Recém-instalado, o terminal aberto ainda não tem o caminho novo.
    usual = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Tailscale/tailscale.exe"
    return str(usual) if usual.is_file() else None


def run(*args: str, seconds: int = 20) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(args),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=seconds,
    )


def address_of(status: str) -> str | None:
    """Pela saída de `tailscale status --json`: o nome público do computador, se conectado."""
    try:
        found = json.loads(status or "{}")
    except ValueError:
        return None
    if not isinstance(found, dict) or found.get("BackendState") != "Running":
        return None
    name = str((found.get("Self") or {}).get("DNSName") or "").rstrip(".").lower()
    return name if name.endswith(".ts.net") else None


def settings_checks(settings: Settings, host: str) -> list[Check]:
    origins = {o.strip().rstrip("/") for o in settings.webauthn_origins.split(",")}
    return [
        Check(
            ok=settings.trust_tailscale_ip and not settings.trust_cloudflare_ip,
            text="Cada aparelho tem o próprio limite de tentativas de senha",
            fix="No .env: TRUST_TAILSCALE_IP=true (e TRUST_CLOUDFLARE_IP fora)",
        ),
        Check(
            ok=settings.webauthn_rp_id == host and f"https://{host}" in origins,
            text="Passkey ligada a este endereço",
            fix=f"No .env: WEBAUTHN_RP_ID={host} e WEBAUTHN_ORIGINS=https://{host}",
        ),
        Check(
            ok=not settings.allow_registration,
            text="Conta nova só com convite",
            fix="No .env: tire ALLOW_REGISTRATION",
        ),
        Check(
            ok=bool(settings.postgres_app_user and settings.postgres_app_password),
            text="A API entra no banco sem ser dona dele",
            fix='Siga "Papel do banco sem superusuário" em docs/runbooks/production.md',
            public_only=True,
        ),
    ]


def newest_age(folder: str, now: float) -> float | None:
    """Há quantos dias foi o arquivo mais novo da pasta; `None` sem pasta ou sem arquivo."""
    path = Path(folder)
    if not folder or not path.is_dir():
        return None
    times = [f.stat().st_mtime for f in path.iterdir() if f.is_file()]
    return (now - max(times)) / DAY if times else None


def backup_check(settings: Settings, now: float) -> Check:
    age = newest_age(settings.backup_copy_dir, now)
    return Check(
        ok=age is not None and age <= BACKUP_DAYS,
        text=f"Cópia do backup fora do projeto, de até {BACKUP_DAYS} dias",
        fix="Configure BACKUP_COPY_DIR e rode o backup (docs/runbooks/backup-restore.md)",
        public_only=True,
    )


type Fetch = Callable[[str], tuple[int, dict[str, str]]]


def fetch(url: str) -> tuple[int, dict[str, str]]:
    """Código e cabeçalhos; 0 quando ninguém respondeu."""
    try:
        with urllib.request.urlopen(url, timeout=10) as response:  # noqa: S310 - endereço próprio
            return response.status, {k.lower(): v for k, v in response.headers.items()}
    except urllib.error.HTTPError as error:
        return error.code, {}
    except (urllib.error.URLError, OSError):
        return 0, {}


def running_checks(get: Fetch) -> list[Check]:
    up = get(f"http://localhost:{WEB_PORT}/api/health")[0] == HTTPStatus.OK
    return [
        Check(ok=up, text="O app está no ar", fix="Rode `pnpm start:prod` noutro terminal"),
        Check(
            # 404 é o esperado: fora de produção a API mostra a documentação dela.
            ok=up and get("http://127.0.0.1:8000/docs")[0] == HTTPStatus.NOT_FOUND,
            text="Está no modo de produção",
            fix="Feche o `pnpm start:all` e rode `pnpm start:prod`",
        ),
    ]


def reachable(address: str, port: int) -> bool:
    try:
        with socket.create_connection((address, port), timeout=1):
            return True
    except OSError:
        return False


def own_addresses() -> list[str]:
    """Os endereços deste computador na rede de casa."""
    try:
        found = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        return []
    return [a for a in found if not a.startswith("127.")]


def port_check(addresses: list[str], opens: Callable[[str, int], bool]) -> Check:
    exposed = sorted({name for a in addresses for port, name in PORTS.items() if opens(a, port)})
    return Check(
        ok=not exposed,
        text="Nada aberto direto na rede de casa",
        fix=f"Está aberto na rede: {', '.join(exposed)}. Suba só pelo `pnpm start:prod`",
    )


def exposed_problems(get: Fetch, base: str) -> list[str]:
    """O que o endereço aberto mostra de errado, visto de fora."""
    status, headers = get(base)
    if status != HTTPStatus.OK:
        return [f"a página não abriu (resposta {status})"]
    problems = [f"falta a proteção {name}" for name in SAFE_HEADERS if name not in headers]
    # A primeira redireciona ou não existe; nenhuma das duas pode mostrar a documentação.
    problems += [
        f"{path} está visível"
        for path in ("/api/docs", "/api/openapi.json")
        if get(base + path)[0] == HTTPStatus.OK
    ]
    return problems


def allowed(checks: list[Check], *, public: bool) -> bool:
    return all(c.ok or (c.public_only and not public) for c in checks)


def show(checks: list[Check]) -> None:
    for check in checks:
        mark = "OK    " if check.ok else ("AVISO " if check.public_only else "FALTA ")
        say(f"  {mark}{check.text}")
        if not check.ok:
            say(f"         -> {check.fix}")
            if check.public_only:
                say("            (obrigatório só para o endereço público)")


def close(tailscale: str) -> bool:
    return all(run(tailscale, kind, "reset").returncode == 0 for kind in ("funnel", "serve"))


def open_address(tailscale: str, host: str, *, public: bool) -> int:
    # Começa do zero: o privado nunca fica aberto para a internet por sobra do público.
    if not close(tailscale):
        say("Não consegui fechar o endereço anterior; nada foi aberto.")
        return 1
    kind = "funnel" if public else "serve"
    say("Abrindo... Na primeira vez o Tailscale mostra um link para você autorizar no navegador.")
    done = subprocess.run([tailscale, kind, "--bg", str(WEB_PORT)], check=False)
    if done.returncode != 0:
        say("O Tailscale não abriu o endereço (veja acima).")
        return 1
    base = f"https://{host}"
    # O certificado do endereço novo leva até alguns minutos.
    problems = exposed_problems(fetch, base)
    for _ in range(18):
        if not problems or not problems[0].startswith("a página não abriu"):
            break
        time.sleep(10)
        problems = exposed_problems(fetch, base)
    if problems:
        close(tailscale)
        say(f"Fechei o endereço, porque {'; '.join(problems)}.")
        return 1
    say(f"Pronto: {base}")
    say("Quem abre: " + ("qualquer pessoa com o endereço." if public else "só os seus aparelhos."))
    say("Ele volta sozinho ao ligar o computador. Para fechar: pnpm remote:off")
    return 0


def gather(settings: Settings, host: str) -> list[Check]:
    return [
        *settings_checks(settings, host),
        *running_checks(fetch),
        port_check(own_addresses(), reachable),
        backup_check(settings, time.time()),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Abre o app para o celular, pelo Tailscale.")
    parser.add_argument("action", choices=("check", "private", "public", "off"))
    action = parser.parse_args(argv).action
    tailscale = find_tailscale()
    if tailscale is None:
        say("Falta o Tailscale. Instale com `winget install Tailscale.Tailscale` e entre na conta.")
        return 1
    if action == "off":
        done = close(tailscale)
        say("Endereço fechado." if done else "Não consegui fechar: rode `tailscale funnel reset`.")
        return 0 if done else 1
    host = address_of(run(tailscale, "status", "--json").stdout)
    if host is None:
        say(
            "O Tailscale está desconectado ou sem MagicDNS. Abra-o, entre na conta e tente de novo."
        )
        return 1
    say(f"Endereço deste computador: https://{host}\n")
    checks = gather(Settings(), host)
    show(checks)
    say("\nSó você pode conferir:")
    for item in MANUAL:
        say(f"  - {item}")
    if action == "check":
        return 0 if allowed(checks, public=True) else 1
    public = action == "public"
    if not allowed(checks, public=public):
        say("\nNada foi aberto: resolva o que está acima e rode de novo.")
        return 1
    say("")
    return open_address(tailscale, host, public=public)


if __name__ == "__main__":
    sys.exit(main())
