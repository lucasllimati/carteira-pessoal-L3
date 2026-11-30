"""Garante que toda pasta do repositório está documentada.

Regras (sobre os arquivos no índice do git, ou seja, o que vai ser commitado):

1. Precisa de documentação toda pasta que tem arquivos próprios (fora os
   ignorados abaixo) ou mais de uma subpasta, além da raiz.
2. O arquivo de documentação da pasta cita o nome de cada arquivo e de cada
   subpasta direta. Arquivo novo sem menção no README = falha.
3. Exceções de nome do arquivo de documentação:
   - `.github/` usa `SOBRE.md`: o GitHub exibiria `.github/README.md` no lugar
     do README da raiz.
   - `.claude/` inteiro é documentado só em `.claude/README.md`: um README.md
     dentro de `rules/`, `commands/` ou `agents/` seria carregado pelo Claude
     Code como regra, comando ou agente.
4. Subpastas de `apps/api/tests/` espelham `src/` e não precisam de README
   próprio; o README de `tests/` cita cada uma.
5. Todo caminho citado no mapa do projeto (`.claude/skills/project-map/SKILL.md`)
   existe: o mapa é o atalho do Claude para não varrer pastas, e um mapa velho
   manda para o lugar errado.

Uso: uv run python scripts/check_docs.py
"""

import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
DOC_DEFAULT = "README.md"
DOC_OVERRIDES = {PurePosixPath(".github"): "SOBRE.md"}
IGNORED_FILES = {"README.md", "SOBRE.md", "__init__.py", "py.typed", ".gitkeep"}
CLAUDE_DIR = PurePosixPath(".claude")
MIRROR_ROOTS = (PurePosixPath("apps/api/tests"),)
PROJECT_MAP = PurePosixPath(".claude/skills/project-map/SKILL.md")
MAP_PREFIXES = {
    "api": "apps/api/src/carteira/",
    "test": "apps/api/tests/",
    "web": "apps/web/src/",
    "doc": "docs/",
}
MAP_PATH = re.compile(r"`((?:api|test|web|doc):[^`\s]+|(?:apps|docs|scripts)/[^`\s]+)`")


def tracked_files() -> list[PurePosixPath]:
    result = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    return [PurePosixPath(p) for p in result.stdout.decode().split("\0") if p]


def doc_name(directory: PurePosixPath) -> str:
    return DOC_OVERRIDES.get(directory, DOC_DEFAULT)


def is_mirror_subdir(directory: PurePosixPath) -> bool:
    return any(root in directory.parents for root in MIRROR_ROOTS)


def read_doc(directory: PurePosixPath) -> str | None:
    path = ROOT / directory / doc_name(directory)
    return path.read_text(encoding="utf-8") if path.is_file() else None


def check_claude(files: list[PurePosixPath]) -> list[str]:
    doc = read_doc(CLAUDE_DIR)
    if doc is None:
        return [f"{CLAUDE_DIR}/README.md não existe"]
    required: set[str] = set()
    for file in files:
        rel = file.relative_to(CLAUDE_DIR)
        if rel.parts[0] == "skills" and len(rel.parts) > 1:
            required.add(rel.parts[1])
        elif file.name not in IGNORED_FILES:
            required.add(file.name)
        if len(rel.parts) > 1:
            required.add(rel.parts[0])
    return [
        f"{CLAUDE_DIR}/README.md não cita `{name}`" for name in sorted(required) if name not in doc
    ]


def check_map(files: list[PurePosixPath]) -> list[str]:
    """Caminhos do mapa (`api:...`, `web:...`, `docs/...`) que não existem mais."""
    path = ROOT / PROJECT_MAP
    if not path.is_file():
        return [f"{PROJECT_MAP} não existe"]
    tracked = {str(f) for f in files}
    problems = []
    for cited in sorted(set(MAP_PATH.findall(path.read_text(encoding="utf-8")))):
        prefix, sep, rest = cited.partition(":")
        full = MAP_PREFIXES[prefix] + rest if sep else cited
        is_dir = full.endswith("/")
        found = any(f.startswith(full) for f in tracked) if is_dir else full in tracked
        if not found:
            problems.append(f"{PROJECT_MAP} cita `{cited}`, que não existe")
    return problems


def main() -> int:
    files = tracked_files()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # acentos no console do Windows
    claude_files = [f for f in files if CLAUDE_DIR in f.parents]
    other_files = [f for f in files if CLAUDE_DIR not in f.parents]

    child_files: dict[PurePosixPath, set[str]] = defaultdict(set)
    child_dirs: dict[PurePosixPath, set[str]] = defaultdict(set)
    for file in other_files:
        child_files[file.parent].add(file.name)
        for parent in file.parents:
            if parent != PurePosixPath("."):
                child_dirs[parent.parent].add(parent.name)

    problems = check_claude(claude_files) + check_map(files)
    for directory in sorted(set(child_files) | set(child_dirs)):
        if is_mirror_subdir(directory):
            continue
        own_files = child_files[directory] - IGNORED_FILES
        subdirs = child_dirs[directory]
        needs_doc = directory == PurePosixPath(".") or own_files or len(subdirs) > 1
        if not needs_doc:
            continue
        doc = read_doc(directory)
        location = directory / doc_name(directory)
        if doc is None:
            problems.append(f"{location} não existe")
            continue
        problems.extend(
            f"{location} não cita `{name}`"
            for name in sorted(own_files | subdirs)
            if name not in doc
        )

    if problems:
        print("Documentação desatualizada (atualize o README da pasta):")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("Documentação por pasta OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
