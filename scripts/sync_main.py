"""Arruma o repositório local depois de um merge: `pnpm sync` (ou `--dry-run` para só ver).

1. Busca o GitHub (`fetch --prune`) e atualiza a `main` local, só por avanço rápido.
2. Apaga cada branch local cuja branch no GitHub já foi apagada (o GitHub apaga ao fazer
   o merge) **e** que não tem nenhum commit fora da `main` (`git cherry`). Se ela estiver
   aberta num worktree sem alterações, remove o worktree antes.
3. Mantém, com o motivo: a `main`, branch com PR aberto, branch nunca enviada, branch com
   commit fora da `main` e worktree com alterações. Nada com trabalho é apagado.
4. Remove as tags locais (v1.0.0, v1.1.0…) e para de baixá-las: elas continuam no GitHub,
   com as notas de cada versão, mas não enchem a lista de branches do editor
   (`--keep-tags` para manter).
5. Lista branches que sobraram no GitHub sem PR aberto, para apagar lá se quiser.
"""

from __future__ import annotations

import argparse
import io
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
MAIN = "main"
# Branch do release-please: some sozinha quando o PR de versão é mesclado.
KEEP_REMOTE = {MAIN, "HEAD", "release-please--branches--main"}


class Branch(NamedTuple):
    name: str
    has_upstream: bool
    gone: bool


def parse_branches(out: str) -> list[Branch]:
    """Lê `git for-each-ref --format=%(refname:short)|%(upstream:short)|%(upstream:track)`."""
    branches = []
    for line in out.splitlines():
        if not line.strip():
            continue
        name, upstream, track = [*line.split("|"), "", ""][:3]
        branches.append(Branch(name, has_upstream=bool(upstream), gone="[gone]" in track))
    return branches


def parse_worktrees(out: str) -> dict[str, str]:
    """Lê `git worktree list --porcelain`: branch → pasta (worktrees destacados ficam fora)."""
    result: dict[str, str] = {}
    path = ""
    for line in out.splitlines():
        if line.startswith("worktree "):
            path = line.removeprefix("worktree ")
        elif line.startswith("branch refs/heads/"):
            result[line.removeprefix("branch refs/heads/")] = path
    return result


def has_unmerged(cherry_out: str) -> bool:
    """`git cherry main <branch>`: "+" é commit cujo conteúdo ainda não está na main."""
    return any(line.startswith("+") for line in cherry_out.splitlines())


def decide(branch: Branch, *, unmerged: bool, dirty: bool) -> str:
    if branch.name == MAIN:
        return "manter: é a main"
    if not branch.has_upstream:
        return "manter: nunca foi enviada ao GitHub"
    if not branch.gone:
        return "manter: ainda existe no GitHub (PR aberto ou em andamento)"
    if unmerged:
        return "manter: tem commit que não está na main (confira antes de apagar)"
    if dirty:
        return "manter: o worktree tem alterações não salvas em commit"
    return "apagar"


def git(*args: str, cwd: Path = ROOT, check: bool = True) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=False
    )
    if check and done.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} falhou:\n{done.stderr.strip()}")
    return done.stdout


def update_main(current: str, *, dry: bool) -> None:
    if dry:
        print(f"- atualizaria a {MAIN} local (avanço rápido)")
        return
    if current == MAIN:
        git("pull", "--ff-only", "--quiet")
    else:
        # Fora da main: atualiza a referência sem trocar de branch (falha se divergiu).
        git("fetch", "origin", f"{MAIN}:{MAIN}", "--quiet")
    print(f"- {MAIN} local atualizada: {git('log', '-1', '--format=%h %s', MAIN).strip()}")


def clean_branches(*, dry: bool) -> None:
    current = git("branch", "--show-current").strip()
    worktrees = parse_worktrees(git("worktree", "list", "--porcelain"))
    refs = git(
        "for-each-ref",
        "--format=%(refname:short)|%(upstream:short)|%(upstream:track)",
        "refs/heads",
    )
    for branch in parse_branches(refs):
        tree = worktrees.get(branch.name)
        unmerged = has_unmerged(git("cherry", MAIN, branch.name))
        is_other_tree = tree is not None and Path(tree).resolve() != ROOT
        dirty = bool(is_other_tree and git("status", "--porcelain", cwd=Path(tree or ".")).strip())
        action = decide(branch, unmerged=unmerged, dirty=dirty)
        if action == "apagar" and branch.name == current:
            action = "manter: é a branch aberta aqui; troque para a main e rode de novo"
        if action != "apagar":
            if branch.name != MAIN:
                print(f"- {branch.name}: {action}")
            continue
        if dry:
            print(f"- apagaria {branch.name}" + (f" e o worktree {tree}" if is_other_tree else ""))
            continue
        if is_other_tree and tree:
            git("-c", "core.longpaths=true", "worktree", "remove", "--force", tree, check=False)
        git("branch", "-D", branch.name)
        print(f"- apagada {branch.name}" + (" (e o worktree)" if is_other_tree else ""))
    if not dry:
        git("worktree", "prune")


def clean_tags(*, dry: bool) -> None:
    tags = git("tag", "--list").split()
    if dry:
        print(f"- apagaria {len(tags)} tags locais e pararia de baixá-las")
        return
    if tags:
        git("tag", "-d", *tags)
    git("config", "remote.origin.tagOpt", "--no-tags")
    print(f"- {len(tags)} tags locais removidas (seguem no GitHub); o fetch não as traz mais")


def report_remote() -> None:
    remote = [
        ref.removeprefix("origin/")
        for ref in git("branch", "-r", "--format=%(refname:short)").split()
        if ref.startswith("origin/")
    ]
    open_heads = set(
        git_gh("pr", "list", "--state", "open", "--json", "headRefName", "--jq", ".[].headRefName")
    )
    stale = [b for b in remote if b not in KEEP_REMOTE and b not in open_heads and b != "origin"]
    if stale:
        print("- no GitHub, sem PR aberto (apague lá se não precisar):", ", ".join(sorted(stale)))


def git_gh(*args: str) -> list[str]:
    """`gh` é opcional: sem ele (ou sem login), a lista do GitHub só não aparece."""
    try:
        done = subprocess.run(
            ["gh", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False
        )
    except FileNotFoundError:
        return []
    return done.stdout.split() if done.returncode == 0 else []


def main() -> int:
    # Terminal do Windows em cp1252: sem isso, "rápido" sai como "r?pido".
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="só mostra o que faria")
    parser.add_argument("--keep-tags", action="store_true", help="não mexe nas tags locais")
    args = parser.parse_args()

    git("fetch", "origin", "--prune", "--quiet")
    update_main(git("branch", "--show-current").strip(), dry=args.dry_run)
    clean_branches(dry=args.dry_run)
    if not args.keep_tags:
        clean_tags(dry=args.dry_run)
    report_remote()
    return 0


if __name__ == "__main__":
    sys.exit(main())
