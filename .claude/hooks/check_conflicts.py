"""PostToolUse hook: confere conflitos dos PRs abertos depois de git ou GitHub.

Roda depois de `git commit`, `push`, `merge`, `fetch` ou `pull`, de `pnpm sync` e de
`gh pr create|view|checks|list|merge`. Duas conferências:

1. Cada PR aberto **da pessoa** (`gh pr list --author @me`) que o GitHub marca como
   `CONFLICTING` com a `main`. É o caso de quando um PR entra e os outros passam a
   conflitar: nenhum commit ou push dispara nada nesse momento, então qualquer `gh pr` ou
   `pnpm sync` depois do merge já avisa.
2. O HEAD (numa branch que não é a `main`) contra a `origin/main` e contra a branch de
   cada PR aberto (`git merge-tree`, sem tocar no working tree).

Havendo conflito, devolve ao Claude a lista e o que fazer, para resolver sem esperar
pedido. Nunca bloqueia: erro de rede, `gh` ausente ou repositório sem remoto viram
silêncio e exit 0.
"""

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

TRIGGER = re.compile(
    r"\bgit\b[^\n|;&]*\b(commit|push|merge|fetch|pull)\b"
    r"|\bpnpm\s+sync\b"
    r"|\bgh\s+pr\s+(create|view|checks|list|merge)\b"
)
TIMEOUT = 25
# PR do release-please: o bot mexe nele sozinho.
BOT_BRANCH_PREFIX = "release-please"


@dataclass(frozen=True, slots=True)
class PullRequest:
    number: int
    branch: str
    conflicting: bool


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT, check=False
    )


def _conflicts(cwd: Path, other: str) -> list[str]:
    result = _git(cwd, "merge-tree", "--write-tree", "--name-only", "--no-messages", "HEAD", other)
    if result.returncode != 1:  # 0 = limpo; >1 = erro (ref inexistente etc.)
        return []
    return [line for line in result.stdout.splitlines()[1:] if line.strip()]


def parse_prs(text: str) -> list[PullRequest]:
    """Lê `gh pr list --json number,headRefName,mergeable`; o que não for lista vira vazio."""
    try:
        items = json.loads(text)
    except ValueError:
        return []
    if not isinstance(items, list):
        return []
    found = []
    for item in items:
        if not isinstance(item, dict):
            continue
        number, branch = item.get("number"), item.get("headRefName")
        if not isinstance(number, int) or not isinstance(branch, str) or not branch:
            continue
        if branch.startswith(BOT_BRANCH_PREFIX):
            continue
        found.append(
            PullRequest(number, branch, conflicting=item.get("mergeable") == "CONFLICTING")
        )
    return found


def _open_prs(cwd: Path) -> list[PullRequest]:
    try:
        result = subprocess.run(
            [
                "gh",
                "pr",
                "list",
                "--author",
                "@me",
                "--json",
                "number,headRefName,mergeable",
            ],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    return parse_prs(result.stdout)


def _branch_report(cwd: Path, branch: str, prs: list[PullRequest]) -> list[str]:
    """HEAD contra a `origin/main` e contra a branch de cada outro PR aberto."""
    if not branch or branch in {"HEAD", "main"}:
        return []
    report = []
    main_conflicts = _conflicts(cwd, "origin/main")
    if main_conflicts:
        report.append(f"- com a main: {', '.join(main_conflicts)}")
    for pr in prs:
        if pr.branch == branch:
            continue
        files = _conflicts(cwd, f"origin/{pr.branch}")
        if files:
            report.append(
                f"- com o PR aberto `{pr.branch}` (conflita quando um dos dois entrar): "
                + ", ".join(files)
            )
    return report


def build_message(branch: str, report: list[str], prs: list[PullRequest]) -> str:
    """O texto para o Claude, ou vazio quando não há nada a fazer."""
    parts = []
    waiting = [pr for pr in prs if pr.conflicting]
    if waiting:
        listed = ", ".join(f"#{pr.number} (`{pr.branch}`)" for pr in waiting)
        parts.append(
            f"PRs abertos em conflito com a main, segundo o GitHub: {listed}.\n"
            "Resolva agora, sem esperar pedido: no worktree da branch (ou num novo com "
            "`git worktree add`), `git merge origin/main`, mantenha os dois lados, rode "
            "`scripts/check_docs.py`, faça o commit (nunca `--no-verify`) e envie com push "
            "normal (nunca force push). `docs/roadmap.md`, `docs/security/threat-model.md` e "
            "`docs/plans/README.md` juntam sozinhos pelo `.gitattributes`: confira se não "
            "ficou linha duplicada."
        )
    if report:
        parts.append(
            f"Revisão de conflitos da branch `{branch}`:\n" + "\n".join(report) + "\n"
            "Conflito com a main: faça merge da origin/main, resolva mantendo os dois lados e "
            "envie. Conflito com outro PR: combine a ordem de merge e resolva quando o "
            "primeiro entrar."
        )
    return "\n\n".join(parts)


def main() -> None:
    payload = json.load(sys.stdin)
    command = str(payload.get("tool_input", {}).get("command", ""))
    if not TRIGGER.search(command):
        return
    cwd = Path(payload.get("cwd") or ".")
    try:
        branch = _git(cwd, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        _git(cwd, "fetch", "-q", "origin")
        prs = _open_prs(cwd)
        message = build_message(branch, _branch_report(cwd, branch, prs), prs)
    except (OSError, subprocess.TimeoutExpired):
        return
    if not message:
        return
    print(
        json.dumps(
            {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}}
        )
    )


if __name__ == "__main__":
    main()
