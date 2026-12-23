"""Contrato entre a auditoria da API e os rótulos de "Atividade recente" da web.

Todo código gravado por `audit.record(user_id, "<codigo>", ...)` precisa de uma frase em
português em `apps/web/src/lib/activity-labels.ts`, senão a Conta mostraria um texto
genérico no lugar. E o contrário: rótulo de código que a API não grava mais é lixo.
Só lê arquivos do repositório; nenhum dado.
"""

import ast
import re
from pathlib import Path

API = Path(__file__).resolve().parents[1]
LABELS = Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "activity-labels.ts"

# Códigos que a API monta sem literal na chamada (`_action(existing)`, `a if x else b` e a
# lista de `forget_orphans`): o teste não os acha pela chamada, então ficam listados aqui.
DYNAMIC = {
    "import.created",
    "import.restored",
    "asset.goals_set",
    "asset.goals_cleared",
    "asset.settings_dropped",
    "asset.goals_dropped",
    "asset.profiles_dropped",
}


def recorded_actions() -> set[str]:
    constants: dict[tuple[str, str], str] = {}
    trees = {
        path: ast.parse(path.read_text(encoding="utf-8")) for path in (API / "src").rglob("*.py")
    }
    for path, tree in trees.items():
        for node in tree.body:
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                constants[(path.name, node.targets[0].id)] = node.value.value
    found: set[str] = set()
    for path, tree in trees.items():
        for node in ast.walk(tree):
            is_record = (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "record"
                and len(node.args) >= 2
            )
            if not is_record:
                continue
            action = node.args[1]  # type: ignore[attr-defined]
            if isinstance(action, ast.Constant) and isinstance(action.value, str):
                found.add(action.value)
            elif isinstance(action, ast.Name) and (path.name, action.id) in constants:
                found.add(constants[(path.name, action.id)])
    return found


def labelled_actions() -> set[str]:
    text = LABELS.read_text(encoding="utf-8")
    block = text[text.index("ACTION_LABEL") : text.index("};")]
    return set(re.findall(r'^\s*"([a-z0-9_.]+)":', block, flags=re.MULTILINE))


def test_the_scan_finds_the_audit_calls() -> None:
    # Guarda do próprio teste: se a busca parar de achar as chamadas, o resto passaria à toa.
    assert len(recorded_actions()) > 100
    assert "password.changed" in recorded_actions()


def test_every_audited_action_has_a_portuguese_label() -> None:
    missing = sorted((recorded_actions() | DYNAMIC) - labelled_actions())

    assert missing == [], f"sem rótulo em activity-labels.ts: {missing}"


def test_no_label_is_left_for_an_action_the_api_never_records() -> None:
    stale = sorted(labelled_actions() - (recorded_actions() | DYNAMIC))

    assert stale == [], f"rótulo de ação que a API não grava: {stale}"
