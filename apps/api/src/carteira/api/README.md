# carteira.api: camada HTTP (FastAPI)

| Arquivo | Para que serve |
|---|---|
| `middleware.py` | `BodySizeLimitMiddleware`: recusa com 413 corpos acima de 2 MB + 64 KB antes do parse, pelo `Content-Length` declarado e pela contagem dos bytes recebidos (cobre envio chunked). |
| `formatting.py` | Números na borda HTTP como string decimal, com arredondamento explícito (`cents`, `money_out`, `pct_out`, `plain`). |
| `deps.py` | Dependências: uma transação de banco por requisição (`get_db`), `current_user_id` (sempre da sessão do cookie; 401 sem sessão válida), `logged_in_user_id` (o mesmo login, mas com transação própria que fecha antes da rota: para rotas que não usam o banco e esperam um terceiro lento, como os indicadores do mercado, sem prender conexão do pool), `client_ip` (endereço da conexão; headers forjáveis são ignorados), repositórios e `require_web_client` (anti-CSRF: header `X-Carteira-Client: web` e recusa de `Sec-Fetch-Site: cross-site`). Repositórios por requisição (`users`, `sessions`, `ledger`, `assets`, `allocation`, `income`, `audit`, `events`, `holdings`, `reserve`, `index_rates` e o pacote `import_repositories` da importação, todos na mesma transação), `get_rate_provider` (CDI do Banco Central, um por processo; `None` com `BENCHMARKS_ENABLED=false`; substituível nos testes) e `today` (data de hoje no fuso do app, com UTC−3 fixo se o sistema não tiver a base de fusos; substituível nos testes). `tax` (repositório do prejuízo a compensar inicial). |
| `throttle.py` | `LoginThrottle`: 5 tentativas por (e-mail, IP) e 20 por IP em 15 min; a tentativa é contada antes de verificar a senha (atômico, sem corrida); login certo zera só (e-mail, IP), então ninguém tranca o login de outra pessoa; no máximo 10 mil chaves em memória. `attempt({chave: limite, ...})` é tudo-ou-nada: se uma chave estourou, nada é gravado (IP bloqueado não cria chave nova). O app tem duas instâncias: `login_throttle` (login/cadastro) e `reauth_throttle` (senha pedida de novo em `/account`, uma chave por usuário, fora do alcance de um flood de logins). |
| `report_gate.py` | `ReportGate` (`get_report_gate`, um por processo): relatórios fiscais em paralelo, no máximo 1 por pessoa (o segundo recebe 429 na hora) e `MAX_CONCURRENT_REPORTS` = 2 no processo (espera até 2 s e depois 503). Cada relatório reproduz o ledger inteiro e segura uma conexão: sem o limite, uma conta cheia esgotaria o pool. |
| `routes` | Rotas por recurso (ver [routes/README.md](routes/README.md)). |
| `main.py` | `create_app(settings=None)` monta a aplicação (inclui os handlers que transformam banco indisponível em 503 com mensagem clara e conflito de banco, `IntegrityError`/`DataError`, em 409 genérico, logando só o nome da constraint: o DETAIL do PostgreSQL traria valores do usuário): usa as `Settings` recebidas (testes) ou `get_settings()`, configura o logging com redação de PII, liga a documentação interativa só fora de staging/prod e registra as rotas. Expõe `app` para o uvicorn (`carteira.api.main:app`); em staging/prod com segredos fracos, a importação falha (fail-fast). |

## Rotas atuais

| Método | Caminho | Auth | Ambientes | Resposta |
|---|---|---|---|---|
| GET | `/health` | Não | todos | `{"status": "ok", "version": "<versão>"}`, usado por healthcheck e DAST |
| GET | `/docs`, `/redoc`, `/openapi.json` | Não | só `local` e `test` | Documentação interativa e esquema OpenAPI (404 em staging/prod) |
| POST | `/auth/register`, `/auth/login`, `/auth/logout` | — | todos (cadastro só em local) | Conta e sessão ([routes/README.md](routes/README.md)) |
| GET | `/auth/me` | Sim | todos | E-mail da conta logada |
| POST/GET/DELETE | `/imports` | Sim | todos | Importar, listar e desfazer importações |
| GET | `/portfolio` | Sim | todos | Carteira salva (com cotações opcionais, classe de cada posição, classes com metas, investimentos por valor e patrimônio total) |
| GET | `/portfolio/history` | Sim | todos | Aportes e valor aplicado mês a mês |
| GET/POST, PUT/DELETE `/{id}` | `/trades` | Sim | todos | Extrato e lançamentos manuais |
| GET/POST, DELETE `/{id}` | `/income` | Sim | todos | Proventos: visão geral, extrato e cadastro manual |
| GET/POST, GET/PUT/DELETE `/{id}`, POST/DELETE `/{id}/entries` | `/holdings` | Sim | todos | Renda fixa e outros (investimentos por valor) e seus movimentos |
| GET, PUT/DELETE `/goal/{moeda}` | `/reserve` | Sim | todos | Reserva de emergência e a meta |
| GET/POST, PUT `/{id}/cost`, DELETE `/{id}` | `/corporate-events` | Sim | todos | Eventos da B3 e custo pendente |
| PUT/DELETE | `/assets/{ticker}` | Sim | todos | Classe escolhida para o ativo |
| PUT | `/allocation/targets` | Sim | todos | Metas por classe e moeda |
| POST | `/allocation/plan` | Sim | todos | Plano de aporte (valor no corpo) |
| GET | `/account/export`, `/account/activity` | Sim | todos | Exportação LGPD e atividade recente |
| POST | `/account/sessions/revoke-others`, `/account/delete` | Sim | todos | Sair dos outros dispositivos e apagar a conta (com senha) |

## Como crescer (skill `new-endpoint`)

- `routes/<recurso>.py`: rotas finas (validam, chamam o caso de uso, mapeiam erro → HTTP).
- `schemas/<recurso>.py`: modelos Pydantic de entrada/saída; dinheiro como string decimal.
- `deps.py`: dependências (`current_user`, sessão de banco).
- Todo endpoint, exceto `/health` e auth, exige usuário autenticado e tem teste de isolamento entre usuários.
