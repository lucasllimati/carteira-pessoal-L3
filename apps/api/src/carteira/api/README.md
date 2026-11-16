# carteira.api: camada HTTP (FastAPI)

| Arquivo | Para que serve |
|---|---|
| `middleware.py` | `BodySizeLimitMiddleware`: recusa com 413 corpos acima de 2 MB + 64 KB antes do parse, pelo `Content-Length` declarado e pela contagem dos bytes recebidos (cobre envio chunked). |
| `formatting.py` | Números na borda HTTP como string decimal, com arredondamento explícito (`cents`, `money_out`, `pct_out`, `plain`). |
| `deps.py` | Dependências: uma transação de banco por requisição (`get_db`), `current_user_id` (sempre da sessão do cookie; 401 sem sessão válida), `client_ip` (endereço da conexão; headers forjáveis são ignorados), repositórios e `require_web_client` (anti-CSRF: header `X-Carteira-Client: web` e recusa de `Sec-Fetch-Site: cross-site`). Repositórios por requisição (`users`, `sessions`, `ledger`, `assets`, `allocation`, `income`, `audit`, todos na mesma transação) e `today` (data de hoje no fuso do app, com UTC−3 fixo se o sistema não tiver a base de fusos; substituível nos testes). |
| `throttle.py` | `LoginThrottle`: 5 tentativas por (e-mail, IP) e 20 por IP em 15 min; a tentativa é contada antes de verificar a senha (atômico, sem corrida); login certo zera só (e-mail, IP), então ninguém tranca o login de outra pessoa; no máximo 10 mil chaves em memória. `attempt({chave: limite, ...})` é tudo-ou-nada: se uma chave estourou, nada é gravado (IP bloqueado não cria chave nova). O app tem duas instâncias: `login_throttle` (login/cadastro) e `reauth_throttle` (senha pedida de novo em `/account`, uma chave por usuário, fora do alcance de um flood de logins). |
| `routes` | Rotas por recurso (ver [routes/README.md](routes/README.md)). |
| `main.py` | `create_app(settings=None)` monta a aplicação (inclui o handler que transforma banco indisponível em 503 com mensagem clara): usa as `Settings` recebidas (testes) ou `get_settings()`, configura o logging com redação de PII, liga a documentação interativa só fora de staging/prod e registra as rotas. Expõe `app` para o uvicorn (`carteira.api.main:app`); em staging/prod com segredos fracos, a importação falha (fail-fast). |

## Rotas atuais

| Método | Caminho | Auth | Ambientes | Resposta |
|---|---|---|---|---|
| GET | `/health` | Não | todos | `{"status": "ok", "version": "<versão>"}`, usado por healthcheck e DAST |
| GET | `/docs`, `/redoc`, `/openapi.json` | Não | só `local` e `test` | Documentação interativa e esquema OpenAPI (404 em staging/prod) |
| POST | `/auth/register`, `/auth/login`, `/auth/logout` | — | todos (cadastro só em local) | Conta e sessão ([routes/README.md](routes/README.md)) |
| GET | `/auth/me` | Sim | todos | E-mail da conta logada |
| POST/GET/DELETE | `/imports` | Sim | todos | Importar, listar e desfazer importações |
| GET | `/portfolio` | Sim | todos | Carteira salva (com cotações opcionais) |

## Como crescer (skill `new-endpoint`)

- `routes/<recurso>.py`: rotas finas (validam, chamam o caso de uso, mapeiam erro → HTTP).
- `schemas/<recurso>.py`: modelos Pydantic de entrada/saída; dinheiro como string decimal.
- `deps.py`: dependências (`current_user`, sessão de banco).
- Todo endpoint, exceto `/health` e auth, exige usuário autenticado e tem teste de isolamento entre usuários.
