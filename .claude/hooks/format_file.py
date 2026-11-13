"""PostToolUse hook: formata o arquivo editado pelo Claude.

Lê o JSON do hook no stdin, pega tool_input.file_path e roda o formatter
adequado. Nunca bloqueia: falhas são reportadas em stderr e o exit é 0.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
# Chamado direto pelo node: no Windows o `pnpm` é um .cmd, que o subprocess não
# executa sem shell (e passar argumentos a um .cmd os expõe ao parser do cmd.exe).
PRETTIER_BIN = WEB / "node_modules" / "prettier" / "bin" / "prettier.cjs"
PRETTIER_EXT = {".ts", ".tsx", ".js", ".mjs", ".json", ".css", ".md"}


def _run(cmd: list[str], cwd: Path) -> None:
    try:
        result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    except OSError as exc:  # executável ausente: avisa e segue, nunca bloqueia
        print(f"[format hook] {cmd[0]}: {exc}", file=sys.stderr)
        return
    if result.returncode != 0:
        print(f"[format hook] {' '.join(cmd[:4])}: {result.stderr.strip()[:300]}", file=sys.stderr)


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return
    raw = payload.get("tool_input", {}).get("file_path")
    if not raw:
        return
    path = Path(raw).resolve()
    if not path.is_file() or ROOT not in path.parents:
        return

    suffix = path.suffix.lower()
    if suffix == ".py":
        _run(["uv", "run", "--no-sync", "ruff", "format", str(path)], ROOT)
        _run(["uv", "run", "--no-sync", "ruff", "check", "--fix", "--quiet", str(path)], ROOT)
    elif suffix == ".sql":
        _run(["uv", "run", "--no-sync", "sqlfluff", "fix", "--quiet", str(path)], ROOT)
    elif WEB in path.parents and suffix in PRETTIER_EXT and PRETTIER_BIN.is_file():
        _run(["node", str(PRETTIER_BIN), "--write", str(path)], WEB)


if __name__ == "__main__":
    main()
