# carteira.api.routes: rotas HTTP por recurso

| Arquivo | Para que serve |
|---|---|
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
