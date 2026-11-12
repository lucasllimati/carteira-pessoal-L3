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
PRETTIER_EXT = {".ts", ".tsx", ".js", ".mjs", ".json", ".css", ".md"}


def _run(cmd: list[str], cwd: Path) -> None:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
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
        _run(["uv", "run", "--frozen", "ruff", "format", str(path)], ROOT)
        _run(["uv", "run", "--frozen", "ruff", "check", "--fix", "--quiet", str(path)], ROOT)
    elif suffix == ".sql":
        _run(["uv", "run", "--frozen", "sqlfluff", "fix", "--quiet", str(path)], ROOT)
    elif WEB in path.parents and suffix in PRETTIER_EXT:
        _run(["pnpm", "exec", "prettier", "--write", str(path)], WEB)


if __name__ == "__main__":
    main()
