# carteira.api.routes: rotas HTTP por recurso

| Arquivo | Para que serve |
|---|---|
| `account.py` | Conta e privacidade (LGPD), sempre do usuário da sessão e com o header anti-CSRF em **todas** as rotas, inclusive o GET: `GET /account/export` (JSON `carteira-export` v2 com conta, sessões ativas, importações, lançamentos, proventos, classes escolhidas, metas e atividade; `Content-Disposition: attachment`, `Cache-Control: no-store`; nunca leva hash de senha, hash de token ou `dedupe_key`), `POST /account/sessions/revoke-others` (`{password}` → `{"revoked": n}`, contando só sessões ainda válidas; a sessão atual continua; 403 senha errada) e `POST /account/delete` (`{password, confirmation: "APAGAR"}`; 422 confirmação errada, 403 senha errada, 503 Argon2 ocupado; 204 apaga a conta em cascata e o cookie). As duas rotas com senha somam **5 tentativas por usuário em 15 min** (429) no `reauth_throttle`, separado do login; um 503 também conta. Revogar e apagar ficam no log só com `user_id`; revogar também vai para a auditoria. `GET /account/activity`: as 50 mudanças mais recentes da conta (ação, resumo sem valores, data). |
| `trades.py` | Extrato e lançamentos manuais: `GET /trades` (mais recente primeiro; origem `manual` ou `import` com o nome do arquivo), `POST /trades` (201), `PUT /trades/{id}` e `DELETE /trades/{id}` (204). Ledger revalidado a cada mudança (422 se uma venda ficar maior que a posição); editar ou excluir importado = 409; excluir compra que uma venda usa = 409; lançamento alheio ou id inválido = 404. Valores validados (quantidade > 0, preço ≥ 0, custos com 2 casas, BRL/USD). |
| `income.py` | Proventos: `GET /income` (indicadores por moeda, série mensal até hoje, ranking por ativo com yield on cost e o extrato), `POST /income` (manual; valor > 0 com 2 casas, data com até o pagamento) e `DELETE /income/{id}` (só manuais; importado = 409; alheio = 404). O Excel de Movimentação da B3 entra por `POST /imports`. |
| `allocation.py` | Classes e metas (header anti-CSRF em todas): `PUT /assets/{ticker}` (classe escolhida; 404 se nunca negociado, 422 se não combina com a moeda), `DELETE /assets/{ticker}` (volta à sugestão), `PUT /allocation/targets` (metas de uma moeda somando 100%; vazio apaga; 204) e `POST /allocation/plan` (aporte no **corpo**, nunca na URL; com `quotes`, busca cotações como `GET /portfolio?quotes=true`; sem metas = 422). |
| `auth.py` | `POST /auth/register` (e-mail e senha validados **antes** de tocar no banco; **fechado por padrão**: 403 em staging/prod; no local só a primeira conta, ou todas com `ALLOW_REGISTRATION=true`; 409 e-mail em uso, 422 e-mail/senha inválidos), `POST /auth/login` (401 com mensagem única para e-mail inexistente ou senha errada; 429 pelo limitador; 503 se o Argon2 estiver ocupado), `POST /auth/logout` (204) e `GET /auth/me`. Sessão em cookie `carteira_session` HttpOnly, SameSite=Lax, Secure fora do local ou atrás de proxy https (`X-Forwarded-Proto`), 30 dias. |
| `ledger.py` | Carteira salva, sempre do usuário da sessão: `POST /imports` (201; idempotente: mesmo arquivo → `already_imported`; sobreposição → só os novos; ledger inconsistente → 422 e nada é gravado), `GET /imports`, `DELETE /imports/{id}` (404 se não existir ou for de outro usuário; 409 se outras importações dependem dela) `GET /portfolio[?quotes=true]` (mesmo formato da prévia, `source = "ledger"`, com a classe de cada posição e `classes` por moeda com meta; com `quotes=true` exige o header anti-CSRF, porque envia tickers a terceiro). Importações e exclusões do mesmo usuário são serializadas (advisory lock); valores acima das colunas → 422. `POST /imports` aceita também o Excel de Movimentação da B3 (resposta com `kind: "income"`). `GET /portfolio/history`: aportes do mês (compras com custos, vendas líquidas) e valor aplicado, por moeda, até hoje. |
| `portfolio.py` | `POST /portfolio/preview[?quotes=true]`: recebe um arquivo (multipart, campo `file`, até 2 MB) e devolve a carteira calculada: `summary` por moeda (custo, `current_value` = patrimônio estimado com valor de mercado onde há cotação e custo onde não há, lucro realizado e, com cotações, valor de mercado, resultado não realizado e quantos ativos ficaram sem cotação), `positions` (com `weight_pct`, o % do ativo no valor atual da moeda, e, quando `quotes=true`, cotação, variação do dia, valor de mercado e resultado), `realized`, `errors` por linha e `quotes_requested`; valores como string decimal com 2 casas. O provedor vem da dependência `get_quote_provider` (Yahoo por padrão; substituível nos testes). `GET /portfolio/template.csv`: baixa o modelo CSV. |

## Respostas de erro (`detail` em pt-BR)

| Status | Quando |
|---|---|
| 413 | Arquivo maior que 2 MB |
| 415 | Nem `.xlsx` (verificado pelos bytes iniciais) nem `.csv`/`.txt` |
| 422 | Regra de domínio (venda maior que a posição, day trade, moedas misturadas) ou valores fora do intervalo aceito |

## Segurança

- **Anti-CSRF (até existir login):** `POST /portfolio/preview` exige o header `X-Carteira-Client: web` (força preflight, que a API não aceita de outras origens) e recusa `Sec-Fetch-Site: cross-site` (403). A web envia o header pelo `lib/api.ts`.
- Erro de cálculo ao montar a resposta (ex.: valor absurdo) → 422, nunca 500.

- O handler é síncrono (`def`): o FastAPI o executa no threadpool, sem travar o event loop durante a leitura.
- O tamanho é barrado antes do parse pelo `BodySizeLimitMiddleware` (`api/middleware.py`).

Estas rotas ainda não têm login, por isso **só são registradas em `local`/`test`** (404 em staging/prod, testado). A aplicação não grava nem loga o arquivo (o Starlette pode usar um temporário acima de 1 MB, descartado no fim do request). Quando a autenticação existir, a rota passa a exigir `current_user` (skill `new-endpoint`).
