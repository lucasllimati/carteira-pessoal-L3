"""`scripts/sync_main.py`: o que a limpeza depois do merge apaga e o que mantém."""

import importlib.util
from pathlib import Path
from types import ModuleType

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "sync_main.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("sync_main_script", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_parse_branches_marks_gone_upstream() -> None:
    sync = load()
    out = (
        "main|origin/main|\nfeat/a|origin/feat/a|[gone]\nfix/b|origin/fix/b|[ahead 1]\nlocal/c||\n"
    )
    branches = sync.parse_branches(out)
    assert [(b.name, b.has_upstream, b.gone) for b in branches] == [
        ("main", True, False),
        ("feat/a", True, True),
        ("fix/b", True, False),
        ("local/c", False, False),
    ]


def test_parse_worktrees_maps_branch_to_path() -> None:
    sync = load()
    out = (
        "worktree C:/repo\nHEAD 1\nbranch refs/heads/main\n\n"
        "worktree C:/tmp/w1\nHEAD 2\nbranch refs/heads/feat/a\n\n"
        "worktree C:/tmp/review\nHEAD 3\ndetached\n\n"
    )
    assert sync.parse_worktrees(out) == {"main": "C:/repo", "feat/a": "C:/tmp/w1"}


def test_has_unmerged_reads_git_cherry() -> None:
    sync = load()
    assert sync.has_unmerged("- abc já na main\n- def também\n") is False
    assert sync.has_unmerged("- abc\n+ def ainda não está na main\n") is True
    assert sync.has_unmerged("") is False


def test_decide_deletes_only_gone_and_fully_merged() -> None:
    sync = load()
    gone = sync.Branch("feat/a", has_upstream=True, gone=True)
    assert sync.decide(gone, unmerged=False, dirty=False) == "apagar"
    assert sync.decide(gone, unmerged=True, dirty=False).startswith("manter")
    assert sync.decide(gone, unmerged=False, dirty=True).startswith("manter")


def test_decide_keeps_main_open_and_never_pushed_branches() -> None:
    sync = load()
    main = sync.Branch("main", has_upstream=True, gone=False)
    open_pr = sync.Branch("fix/b", has_upstream=True, gone=False)
    never_pushed = sync.Branch("local/c", has_upstream=False, gone=False)
    for branch in (main, open_pr, never_pushed):
        assert sync.decide(branch, unmerged=False, dirty=False).startswith("manter")
