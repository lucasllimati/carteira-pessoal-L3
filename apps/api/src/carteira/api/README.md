# carteira.api: camada HTTP (FastAPI)

| Arquivo | Para que serve |
|---|---|
| `middleware.py` | `BodySizeLimitMiddleware`: recusa com 413 corpos acima de 2 MB + 64 KB antes do parse, pelo `Content-Length` declarado e pela contagem dos bytes recebidos (cobre envio chunked). |
| `formatting.py` | Números na borda HTTP como string decimal, com arredondamento explícito (`cents`, `money_out`, `pct_out`, `plain`). |
| `deps.py` | Dependências: uma transação de banco por requisição (`get_db`), `current_user_id` (sempre da sessão do cookie; 401 sem sessão válida), `logged_in_user_id` (o mesmo login, mas com transação própria que fecha antes da rota: para rotas que não usam o banco e esperam um terceiro lento, como os indicadores do mercado, sem prender conexão do pool), `client_ip` (endereço da conexão; headers forjáveis são ignorados), repositórios e `require_web_client` (anti-CSRF: header `X-Carteira-Client: web` e recusa de `Sec-Fetch-Site: cross-site`). Repositórios por requisição (`users`, `sessions`, `ledger`, `assets`, `allocation`, `income`, `audit`, `events`, `holdings`, `reserve`, `index_rates` e o pacote `import_repositories` da importação, todos na mesma transação), `get_rate_provider` (CDI do Banco Central, um por processo; `None` com `BENCHMARKS_ENABLED=false`; substituível nos testes) e `today` (data de hoje no fuso do app, com UTC−3 fixo se o sistema não tiver a base de fusos; substituível nos testes). `tax` (repositório do prejuízo a compensar inicial). `two_factor` (repositório da verificação em duas etapas). **Carteira ativa (ADR 0009):** `current_portfolio` / `CurrentPortfolio` lê o header `X-Carteira-Portfolio` e só aceita uma carteira da pessoa da sessão (formato inválido, apagada ou alheia = 404 "Carteira não encontrada."); sem o header, a principal. `main_portfolio` / `MainPortfolio` é sempre a principal. As fábricas `ledger`, `income`, `events`, `holdings`, `allocation`, `asset_settings` e `import_repositories` usam a carteira ativa; `main_ledger`, `main_income` e `main_holdings` (imposto e reserva) usam a principal; `portfolios` dá o `PortfolioRepository`. `current_portfolio` levanta `PortfolioNotFoundError`, que o `main.py` responde como 404 `{detail: "Carteira não encontrada.", code: "portfolio_not_found"}`; o mesmo código sai quando a FK composta `fk_*__portfolios` recusa uma gravação porque a carteira foi apagada no meio (outra aba). `person_ledger` (pessoa inteira, sem carteira) para rotas de dado por pessoa que só precisam do lock (lista de acompanhamento, exclusão da conta): um header velho não as bloqueia. `resolve_portfolio` (a conferência da carteira do header, para rotas que abrem a própria transação) e `PortfolioHeader`. |
| `throttle.py` | `LoginThrottle`: 5 tentativas por (e-mail, IP) e 20 por IP em 15 min; a tentativa é contada antes de verificar a senha (atômico, sem corrida); login certo zera só (e-mail, IP), então ninguém tranca o login de outra pessoa; no máximo 10 mil chaves em memória. `attempt({chave: limite, ...})` é tudo-ou-nada: se uma chave estourou, nada é gravado (IP bloqueado não cria chave nova). O app tem duas instâncias: `login_throttle` (login/cadastro) e `reauth_throttle` (senha pedida de novo em `/account`, uma chave por usuário, fora do alcance de um flood de logins). |
| `report_gate.py` | `ReportGate` (`get_report_gate`, um por processo): relatórios fiscais em paralelo, no máximo 1 por pessoa (o segundo recebe 429 na hora) e `MAX_CONCURRENT_REPORTS` = 2 no processo (espera até 2 s e depois 503). Cada relatório reproduz o ledger inteiro e segura uma conexão: sem o limite, uma conta cheia esgotaria o pool. `get_series_gate`: a mesma regra numa trava própria para a série de valor (`GET /portfolio/value-history`), que também reproduz o ledger e lê muitos preços. `get_income_sync_gate`: uma busca de proventos na B3 por pessoa de cada vez. `get_profile_suggest_gate`: uma sugestão do cadastro pela B3 por pessoa de cada vez. |
| `close_limit.py` | `CloseLookupLimiter` (`get_close_limiter`, um por processo): busca de fechamento (`GET /market/close`) no máximo uma por pessoa de cada vez e 20 por minuto (429). Cada busca pode puxar a série inteira de um ativo e segura uma conexão enquanto espera o provedor: sem o limite, uma sessão em laço esgotaria o pool e faria o provedor bloquear o IP do servidor. |
| `rate_limit.py` | `MutationLimiter` (middleware em `main.py`): alterações (POST, PUT, PATCH, DELETE) numa janela de 60 s, contadas **ao mesmo tempo** por IP (até 600 e 30 importações) e por sessão (hash do cookie; até 120 e 10 importações em `/imports` e `/portfolio/preview`), tudo ou nada; passou, 429 sem tocar no banco. Trocar o cookie a cada pedido não escapa do teto do IP. No máximo 10 mil janelas: quando enche, saem só as vazias e, se não couber, o pedido novo é recusado (uma enxurrada de cookies nunca descarta o contador de quem está usando). |
| `reauth.py` | Confirmações dentro da sessão, comuns a `/account` e `/account/2fa`: `password_check` (senha de novo) e `code_check` (operação do 2FA: entrega a chave mestra, traduz erros em 422/409 e `DecryptionError` em 503), ambos no `reauth_throttle` (5 por pessoa em 15 min, contados antes de conferir e zerados quando a ação dá certo); `master_key` (503 explicando a `APP_MASTER_KEY` ausente); `confirm_code_if_enabled` (com o 2FA ligado, a ação pede também o código). |
| `cookies.py` | Cookies HttpOnly da sessão (`set_session_cookie`, SameSite=Lax) e do desafio do 2FA (`set_challenge_cookie`, SameSite=Strict, `CHALLENGE_COOKIE`); Secure fora do local ou atrás de https. Usados pelo login (`/auth`) e pela troca de senha (`/account`), sem uma rota importar a outra. |
| `routes` | Rotas por recurso (ver [routes/README.md](routes/README.md)). |
| `main.py` | `create_app(settings=None)` monta a aplicação (inclui os handlers que transformam banco indisponível em 503 com mensagem clara e conflito de banco, `IntegrityError`/`DataError`, em 409 genérico, logando só o nome da constraint: o DETAIL do PostgreSQL traria valores do usuário): usa as `Settings` recebidas (testes) ou `get_settings()`, configura o logging com redação de PII, liga a documentação interativa só fora de staging/prod e registra as rotas. Expõe `app` para o uvicorn (`carteira.api.main:app`); em staging/prod com segredos fracos, a importação falha (fail-fast). |

## Rotas atuais

| Método | Caminho | Auth | Ambientes | Resposta |
|---|---|---|---|---|
| GET | `/health` | Não | todos | `{"status": "ok", "version": "<versão>"}`, usado por healthcheck e DAST |
| GET | `/docs`, `/redoc`, `/openapi.json` | Não | só `local` e `test` | Documentação interativa e esquema OpenAPI (404 em staging/prod) |
| POST | `/auth/register`, `/auth/login`, `/auth/login/2fa`, `/auth/logout` | — | todos (cadastro só em local) | Conta, sessão e a segunda etapa do login com 2FA ([routes/README.md](routes/README.md)) |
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
| POST | `/account/sessions/revoke-others`, `/account/delete` | Sim | todos | Sair dos outros dispositivos e apagar a conta (senha e, com o 2FA ligado, um código) |
| GET, POST `/setup` `/enable` `/disable` `/recovery-codes` | `/account/2fa` | Sim | todos | Verificação em duas etapas (TOTP) |
| GET/POST, PATCH/DELETE `/{id}`, POST `/{id}/main` | `/portfolios` | Sim | todos | Carteiras da pessoa; a carteira ativa vai no header `X-Carteira-Portfolio` de todos os outros pedidos (sem ele, a principal) |

## Como crescer (skill `new-endpoint`)

- `routes/<recurso>.py`: rotas finas (validam, chamam o caso de uso, mapeiam erro → HTTP).
- `schemas/<recurso>.py`: modelos Pydantic de entrada/saída; dinheiro como string decimal.
- `deps.py`: dependências (`current_user`, sessão de banco).
- Todo endpoint, exceto `/health` e auth, exige usuário autenticado e tem teste de isolamento entre usuários.
