"""O retrato dos formatos da API que o teste da web usa (`lib/api/schema.json`) está em dia.

Mudou um schema de rota: rode `uv run python scripts/api_schema.py` e o `schema.test.ts` diz
quais tipos de `lib/api/` precisam mudar junto.
"""

import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_the_shape_file_matches_the_api() -> None:
    script = runpy.run_path(str(ROOT / "scripts" / "api_schema.py"))
    saved = script["TARGET"].read_text(encoding="utf-8")
    assert saved == script["render"](), "rode: uv run python scripts/api_schema.py"
