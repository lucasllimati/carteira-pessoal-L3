"""PostToolUse hook: depois de um commit, push ou merge, confere conflitos.

Compara o HEAD com a `origin/main` e com a branch de cada PR aberto
(`git merge-tree`, sem tocar no working tree). Se houver conflito, devolve ao
Claude a lista de arquivos para ele resolver antes de seguir. Nunca bloqueia:
erro de rede, `gh` ausente ou repositório sem remoto viram silêncio e exit 0.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

TRIGGER = re.compile(r"\bgit\b[^\n|;&]*\b(commit|push|merge)\b")
TIMEOUT = 25


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT, check=False
    )


def _conflicts(cwd: Path, other: str) -> list[str]:
    result = _git(cwd, "merge-tree", "--write-tree", "--name-only", "--no-messages", "HEAD", other)
    if result.returncode != 1:  # 0 = limpo; >1 = erro (ref inexistente etc.)
        return []
    return [line for line in result.stdout.splitlines()[1:] if line.strip()]


def _open_pr_branches(cwd: Path, current: str) -> list[str]:
    try:
        result = subprocess.run(
            ["gh", "pr", "list", "--json", "headRefName", "--jq", ".[].headRefName"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [b for b in result.stdout.split() if b and b != current]


def main() -> None:
    payload = json.load(sys.stdin)
    command = str(payload.get("tool_input", {}).get("command", ""))
    if not TRIGGER.search(command):
        return
    cwd = Path(payload.get("cwd") or ".")
    try:
        branch = _git(cwd, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        if not branch or branch in {"HEAD", "main"}:
            return
        _git(cwd, "fetch", "-q", "origin")
        report = []
        main_conflicts = _conflicts(cwd, "origin/main")
        if main_conflicts:
            report.append(f"- com a main: {', '.join(main_conflicts)}")
        for other in _open_pr_branches(cwd, branch):
            files = _conflicts(cwd, f"origin/{other}")
            if files:
                report.append(
                    f"- com o PR aberto `{other}` (conflita quando um dos dois entrar): "
                    + ", ".join(files)
                )
    except (OSError, subprocess.TimeoutExpired):
        return
    if not report:
        return
    message = (
        f"Revisão de conflitos da branch `{branch}`:\n" + "\n".join(report) + "\n"
        "Conflito com a main: faça merge da origin/main, resolva mantendo os dois lados e envie. "
        "Conflito com outro PR: combine a ordem de merge e resolva quando o primeiro entrar."
    )
    print(
        json.dumps(
            {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}}
        )
    )


if __name__ == "__main__":
    main()
