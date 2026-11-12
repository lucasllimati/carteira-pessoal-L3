# carteira.api: camada HTTP (FastAPI)

| Arquivo | Para que serve |
|---|---|
| `main.py` | `create_app()` monta a aplicação: lê a configuração, configura o logging com redação de PII e registra as rotas. Expõe `app` para o uvicorn (`carteira.api.main:app`). |

## Rotas atuais

| Método | Caminho | Auth | Resposta |
|---|---|---|---|
| GET | `/health` | Não | `{"status": "ok", "version": "<versão>"}`, usado por healthcheck e pelo DAST |

## Como crescer (skill `new-endpoint`)

- `routes/<recurso>.py`: rotas finas (validam, chamam o caso de uso, mapeiam erro → HTTP).
- `schemas/<recurso>.py`: modelos Pydantic de entrada/saída; dinheiro como string decimal.
- `deps.py`: dependências (`current_user`, sessão de banco).
- Todo endpoint, exceto `/health` e auth, exige usuário autenticado e tem teste de isolamento entre usuários.
