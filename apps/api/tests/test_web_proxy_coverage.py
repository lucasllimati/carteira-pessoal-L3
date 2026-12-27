"""O site repassa à API todos os caminhos que ela tem.

O Next só encaminha `/api/<recurso>` dos recursos listados em `next.config.ts`. Uma rota nova
fora da lista passa em todos os testes da API e dá 404 no navegador (aconteceu com `/pension`
em 2026-12-27). Aqui a lista é comparada com o OpenAPI do app.
"""

import base64
import re
from pathlib import Path

from carteira.api.main import create_app
from carteira.core.config import AppEnv, Settings

CONFIG = Path(__file__).resolve().parents[2] / "web" / "next.config.ts"


def forwarded() -> set[str]:
    text = CONFIG.read_text(encoding="utf-8")
    block = re.search(r"\.\.\.\[(.*?)\]\.map\(\(resource\)", text, re.DOTALL)
    assert block is not None, "a lista de recursos mudou de formato em next.config.ts"
    return set(re.findall(r'"([a-z-]+)"', block.group(1)))


def test_every_api_resource_reaches_the_browser() -> None:
    settings = Settings(
        _env_file=None,
        app_env=AppEnv.TEST,
        app_master_key=base64.b64encode(b"k" * 32).decode(),
        app_session_secret="s" * 32,
    )
    paths = create_app(settings).openapi()["paths"]
    resources = {path.split("/")[1] for path in paths} - {"health"}  # tem regra própria
    assert resources - forwarded() == set()
