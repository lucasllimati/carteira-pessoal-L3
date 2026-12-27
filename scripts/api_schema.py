"""Retrato dos formatos da API para o teste da web (`apps/web/src/lib/api/schema.json`).

    uv run python scripts/api_schema.py          grava
    uv run python scripts/api_schema.py --check  só confere (sai com 1 se estiver velho)

Sai do OpenAPI do FastAPI, só com o que importa para comparar: por rota, o formato que entra e o
que sai; por formato, cada campo, se é obrigatório e se aceita nulo. Nada de dado: só nomes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from carteira.api.main import create_app
from carteira.core.config import Settings

TARGET = (
    Path(__file__).resolve().parents[1] / "apps" / "web" / "src" / "lib" / "api" / "schema.json"
)
_OK = ("200", "201", "202")


def _shape(schema: dict[str, Any]) -> dict[str, Any]:
    """O formato de um campo: referência, lista, mapa, valores fixos ou tipo simples."""
    options = schema.get("anyOf") or schema.get("oneOf")
    if options:
        kept = [_shape(o) for o in options if o.get("type") != "null"]
        shape = kept[0] if len(kept) == 1 else {"any": kept}
        return {**shape, "null": True} if len(kept) < len(options) else shape
    if "$ref" in schema:
        return {"ref": schema["$ref"].rsplit("/", 1)[-1]}
    if "enum" in schema or "const" in schema:
        return {"enum": schema.get("enum", [schema.get("const")])}
    if schema.get("type") == "array":
        return {"list": _shape(schema.get("items", {}))}
    if isinstance(schema.get("additionalProperties"), dict):
        return {"map": _shape(schema["additionalProperties"])}
    return {"type": schema.get("type", "any")}


def _content(part: dict[str, Any] | None) -> dict[str, Any] | None:
    body = (part or {}).get("content", {}).get("application/json")
    return _shape(body["schema"]) if body and body.get("schema") else None


def build() -> dict[str, Any]:
    spec = create_app(Settings(_env_file=None)).openapi()  # type: ignore[call-arg]
    routes: dict[str, Any] = {}
    for path, methods in spec["paths"].items():
        for method, operation in methods.items():
            found = (operation["responses"].get(code) for code in _OK)
            out = next((_content(r) for r in found if r), None)
            entry = {"in": _content(operation.get("requestBody")), "out": out}
            routes[f"{method.upper()} {path}"] = {k: v for k, v in entry.items() if v}
    models: dict[str, Any] = {}
    for name, schema in spec["components"]["schemas"].items():
        if "enum" in schema:
            models[name] = {"enum": schema["enum"]}
            continue
        required = set(schema.get("required", []))
        models[name] = {
            "fields": {
                key: {**_shape(value), **({} if key in required else {"optional": True})}
                for key, value in schema.get("properties", {}).items()
            }
        }
    return {"routes": routes, "models": models}


def render() -> str:
    """Uma linha por rota e por formato: a diferença no Git fica legível."""
    parts = []
    for title, items in build().items():
        lines = [
            f"    {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, sort_keys=True)}"
            for k, v in sorted(items.items())
        ]
        parts.append(f'  "{title}": {{\n' + ",\n".join(lines) + "\n  }")
    return "{\n" + ",\n".join(parts) + "\n}\n"


def main() -> int:
    text = render()
    if "--check" in sys.argv[1:]:
        return 0 if TARGET.exists() and TARGET.read_text("utf-8") == text else 1
    TARGET.write_text(text, "utf-8", newline="\n")
    print(f"{TARGET.name}: {len(text) // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
