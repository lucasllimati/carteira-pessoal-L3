# carteira.api.routes: rotas HTTP por recurso

| Arquivo | Para que serve |
|---|---|
| `portfolio.py` | `POST /portfolio/preview`: recebe um arquivo (multipart, campo `file`, até 2 MB) e devolve a carteira calculada: `summary` (custo e lucro realizado por moeda), `positions`, `realized` e `errors` por linha; valores como string decimal com 2 casas. `GET /portfolio/template.csv`: baixa o modelo CSV. |

## Respostas de erro (`detail` em pt-BR)

| Status | Quando |
|---|---|
| 413 | Arquivo maior que 2 MB |
| 415 | Nem `.xlsx` (verificado pelos bytes iniciais) nem `.csv`/`.txt` |
| 422 | Regra de domínio: venda maior que a posição, day trade, moedas misturadas |

## Segurança

Estas rotas ainda não têm login, por isso **só são registradas em `local`/`test`** (404 em staging/prod, testado). O arquivo é lido em memória, nunca gravado nem logado. Quando a autenticação existir, a rota passa a exigir `current_user` (skill `new-endpoint`).
