"""Liga o backup automático: `pnpm backup:setup`.

Pergunta onde gravar os backups e onde guardar a chave que os abre, gera a chave, escreve as
duas linhas no `.env` e faz o primeiro backup, já conferido num banco descartável. Depois
disso a API faz um por dia, enquanto o app estiver ligado (`application/daily_backup.py`).

- Nunca mostra o conteúdo do `.env` nem da chave, e não troca uma configuração que já existe.
- A chave não pode ficar no projeto nem na pasta dos backups (`backup-keygen` recusa).
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
_SET = re.compile(r"^\s*(BACKUP_DIR|BACKUP_AGE_RECIPIENT)\s*=\s*[^\s#]", re.MULTILINE)
_EMPTY = re.compile(r"^\s*(?:BACKUP_DIR|BACKUP_AGE_RECIPIENT)\s*=\s*(?:#.*)?$")
_PUBLIC = re.compile(r"^BACKUP_AGE_RECIPIENT=(age1[0-9a-z]+)\s*$", re.MULTILINE)


def already_set(text: str) -> bool:
    return _SET.search(text) is not None


def with_backup(text: str, folder: Path, public: str) -> str:
    """O `.env` com as duas linhas no fim; as vazias saem, o resto fica byte a byte."""
    kept = [line for line in text.splitlines(keepends=True) if not _EMPTY.match(line.rstrip())]
    body = "".join(kept)
    if body and not body.endswith("\n"):
        body += "\n"
    return f"{body}BACKUP_DIR={folder.as_posix()}\nBACKUP_AGE_RECIPIENT={public}\n"


def default_folder() -> Path:
    cloud = os.environ.get("ONEDRIVE")
    return (Path(cloud) if cloud else Path.home()) / "Backups" / "Carteira"


def ask(question: str, default: Path | None = None) -> Path:
    hint = f" [{default}]" if default else ""
    while True:
        answer = input(f"{question}{hint}: ").strip().strip('"')
        if answer or default:
            return Path(answer or str(default)).expanduser()
        print("Digite um caminho.")


def admin(*args: str) -> str:
    done = subprocess.run(
        [sys.executable, "-m", "carteira.admin", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        check=False,
    )
    if done.returncode != 0:
        print(done.stdout + done.stderr)
        raise SystemExit("O passo acima falhou. Nada mais foi feito.")
    return done.stdout


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    if not ENV.is_file():
        raise SystemExit("Não achei o arquivo .env do projeto.")
    before = ENV.read_text(encoding="utf-8")
    if already_set(before):
        raise SystemExit("O backup já está configurado no .env. Nada foi mudado.")
    print("1. Onde gravar os backups? Eles saem cifrados: pode ser uma pasta da nuvem.")
    folder = ask("Pasta dos backups", default_folder()).resolve()
    print("\n2. Onde guardar a chave que abre os backups? O melhor é um pendrive.")
    print("   Sem ela ninguém abre os backups, nem você.")
    key = ask("Arquivo da chave (ex.: E:/chave-carteira.agekey)").resolve()
    if key.exists():
        raise SystemExit("Esse arquivo já existe. Escolha outro nome.")
    if key.is_relative_to(folder):
        raise SystemExit("A chave não pode ficar junto dos backups. Escolha outra pasta.")
    folder.mkdir(parents=True, exist_ok=True)
    key.parent.mkdir(parents=True, exist_ok=True)
    found = _PUBLIC.search(admin("backup-keygen", "--out", str(key)))
    if found is None:
        raise SystemExit("Não consegui ler a chave pública. O .env não foi mudado.")
    ENV.write_text(with_backup(before, folder, found.group(1)), encoding="utf-8")
    print("\n3. Fazendo e conferindo o primeiro backup. Leva cerca de um minuto…")
    admin("backup")
    newest = max(folder.glob("carteira-*.dump.age"), default=None)
    if newest is None:
        raise SystemExit("O backup não apareceu na pasta. Confira se o Docker está aberto.")
    print(admin("backup-check", str(newest), "--identity", str(key)))
    print(f"Pronto. Feche e abra o app: ele passa a fazer um backup por dia em {folder}.")
    print(f"Guarde uma cópia de {key} no gerenciador de senhas ou num pendrive.")


if __name__ == "__main__":
    main()
