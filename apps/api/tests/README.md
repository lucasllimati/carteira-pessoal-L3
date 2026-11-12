# apps/api/tests: testes da API

| Arquivo | O que verifica |
|---|---|
| `test_health.py` | `GET /health` responde 200 com `status: ok` |
| `test_logging.py` | `redact()` mascara CPF (com/sem pontuação), CNPJ e números de cartão, e preserva valores comuns |

## Organização

- Subpastas **espelham** `src/carteira/` (`tests/domain/...`, `tests/api/...`) e não precisam de README próprio; o comportamento está documentado no README da pasta de código correspondente.
- `fixtures/<fonte>/`: golden files **sintéticos ou anonimizados** dos parsers (entrada + `*.expected.json`).
- Marcadores: `@pytest.mark.fiscal` (casos de `docs/fiscal/casos/`) e `@pytest.mark.integration` (PostgreSQL real via testcontainers).

## Rodar

```bash
uv run pytest                 # tudo, com warnings tratados como erro
uv run pytest -m fiscal       # só casos fiscais
uv run pytest --cov           # com cobertura (mínimo 80%; domínio fiscal 95%)
```

Regras completas: `.claude/rules/testing.md`.
