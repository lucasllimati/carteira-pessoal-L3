"""Hook `.claude/hooks/check_conflicts.py` (confere os PRs abertos depois de mexer em git ou
no GitHub) e as junções automáticas de docs que só crescem no fim (`.gitattributes`)."""

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[3]
GIT = shutil.which("git") or "git"
HOOK = ROOT / ".claude" / "hooks" / "check_conflicts.py"
APPEND_ONLY_DOCS = [
    "docs/roadmap.md",
    "docs/security/threat-model.md",
    "docs/plans/README.md",
]


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_conflicts_hook", HOOK)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "command",
    [
        "git commit -q -F msg.txt",
        "git push -q origin feat/a",
        "git merge --no-commit --no-ff origin/main",
        "git fetch -q origin",
        "pnpm sync",
        "pnpm sync --dry-run",
        "gh pr create -B main -H feat/a -t titulo -F pr.md",
        "gh pr checks 486 --json name,state",
        "gh pr view 486 --json mergeable",
        "gh pr list --json number",
        "gh pr merge 486",
    ],
)
def test_the_hook_runs_after_git_and_pull_request_commands(command: str) -> None:
    assert load().TRIGGER.search(command)


@pytest.mark.parametrize(
    "command",
    [
        "git status",
        "git log --oneline -3",
        "ls -la",
        "pnpm test",
        "gh pr diff 486",
        "uv run pytest",
    ],
)
def test_the_hook_stays_quiet_for_everything_else(command: str) -> None:
    assert not load().TRIGGER.search(command)


def test_only_pull_requests_github_calls_conflicting_are_picked() -> None:
    hook = load()
    listing = json.dumps(
        [
            {"number": 486, "headRefName": "feat/a", "mergeable": "CONFLICTING"},
            {"number": 487, "headRefName": "feat/b", "mergeable": "MERGEABLE"},
            {"number": 488, "headRefName": "feat/c", "mergeable": "UNKNOWN"},
        ]
    )

    assert hook.parse_prs(listing) == [
        hook.PullRequest(486, "feat/a", conflicting=True),
        hook.PullRequest(487, "feat/b", conflicting=False),
        hook.PullRequest(488, "feat/c", conflicting=False),
    ]


@pytest.mark.parametrize("text", ["", "não é json", "{}", '{"number": 1}', "[1, 2]", "null"])
def test_a_broken_listing_is_silence_not_a_crash(text: str) -> None:
    assert load().parse_prs(text) == []


def test_the_release_bot_branch_is_not_ours_to_fix() -> None:
    hook = load()
    listing = json.dumps(
        [
            {
                "number": 485,
                "headRefName": "release-please--branches--main",
                "mergeable": "CONFLICTING",
            }
        ]
    )

    assert hook.parse_prs(listing) == []


def test_the_message_names_each_pull_request_and_what_to_do() -> None:
    hook = load()
    message = hook.build_message(
        "feat/a",
        [],
        [hook.PullRequest(486, "feat/a", conflicting=True), hook.PullRequest(487, "feat/b", True)],
    )

    assert "#486" in message
    assert "feat/a" in message
    assert "#487" in message
    assert "feat/b" in message
    assert "origin/main" in message
    assert "force" in message  # nunca force push
    assert "sem esperar pedido" in message


def test_no_conflict_means_no_message() -> None:
    hook = load()

    assert hook.build_message("feat/a", [], []) == ""
    assert (
        hook.build_message("main", [], [hook.PullRequest(487, "feat/b", conflicting=False)]) == ""
    )


def test_the_branch_report_still_reaches_the_message() -> None:
    hook = load()

    message = hook.build_message("feat/a", ["- com a main: docs/x.md"], [])

    assert "feat/a" in message
    assert "docs/x.md" in message


@pytest.mark.parametrize("path", APPEND_ONLY_DOCS)
def test_append_only_docs_merge_by_union(path: str) -> None:
    result = subprocess.run(  # noqa: S603 - argumentos fixos do git, só em teste
        [GIT, "check-attr", "merge", "--", path],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip().endswith("merge: union")


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603 - argumentos fixos do git, só em teste
        [GIT, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_two_branches_adding_a_line_at_the_end_merge_without_conflict(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / ".gitattributes").write_text(
        (ROOT / ".gitattributes").read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
    )
    docs = tmp_path / "docs"
    docs.mkdir()
    roadmap = docs / "roadmap.md"
    roadmap.write_text("- ✅ antigo\n", encoding="utf-8", newline="\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "base")
    for name in ("a", "b"):
        git(tmp_path, "checkout", "-q", "-b", name, "main")
        roadmap.write_text(f"- ✅ antigo\n- ✅ novo {name}\n", encoding="utf-8", newline="\n")
        git(tmp_path, "commit", "-q", "-am", name)

    git(tmp_path, "merge", "-q", "--no-edit", "a")

    merged = roadmap.read_text(encoding="utf-8")
    assert "- ✅ antigo" in merged
    assert "novo a" in merged
    assert "novo b" in merged
    assert "<<<<<<<" not in merged
