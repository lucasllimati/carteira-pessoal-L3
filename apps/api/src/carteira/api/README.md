# carteira.api: camada HTTP (FastAPI)

| Arquivo | Para que serve |
|---|---|
| `middleware.py` | `BodySizeLimitMiddleware`: recusa com 413 corpos acima de 2 MB + 64 KB antes do parse, pelo `Content-Length` declarado e pela contagem dos bytes recebidos (cobre envio chunked). |
| `routes` | Rotas por recurso (ver [routes/README.md](routes/README.md)). |
| `main.py` | `create_app(settings=None)` monta a aplicação: usa as `Settings` recebidas (testes) ou `get_settings()`, configura o logging com redação de PII, liga a documentação interativa só fora de staging/prod e registra as rotas. Expõe `app` para o uvicorn (`carteira.api.main:app`); em staging/prod com segredos fracos, a importação falha (fail-fast). |

## Rotas atuais

| Método | Caminho | Auth | Ambientes | Resposta |
|---|---|---|---|---|
| GET | `/health` | Não | todos | `{"status": "ok", "version": "<versão>"}`, usado por healthcheck e DAST |
| GET | `/docs`, `/redoc`, `/openapi.json` | Não | só `local` e `test` | Documentação interativa e esquema OpenAPI (404 em staging/prod) |

## Como crescer (skill `new-endpoint`)

- `routes/<recurso>.py`: rotas finas (validam, chamam o caso de uso, mapeiam erro → HTTP).
- `schemas/<recurso>.py`: modelos Pydantic de entrada/saída; dinheiro como string decimal.
- `deps.py`: dependências (`current_user`, sessão de banco).
- Todo endpoint, exceto `/health` e auth, exige usuário autenticado e tem teste de isolamento entre usuários.
