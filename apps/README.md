# apps/: aplicações do monorepo

| Pasta | O que é | Stack | Gerenciador |
| --- | --- | --- | --- |
| `api` | API HTTP + motor de cálculo (posições, preço médio, proventos, IR) + conectores de dados | Python 3.12, FastAPI, SQLAlchemy, PostgreSQL | uv (workspace na raiz) |
| `web` | Interface web responsiva/PWA (carteira, proventos, IR, central financeira) | Next.js 16, React 19, TypeScript, Tailwind | pnpm (workspace na raiz) |

## Como as duas conversam

```mermaid
flowchart LR
  B[Navegador / PWA] --> W[web: Next.js]
  W -->|HTTPS + JSON, valores como string decimal| A[api: FastAPI]
  A --> DB[(PostgreSQL)]
  A --> EXT[Provedores de mercado]
```

- Posição, preço médio, imposto e tudo o que é gravado vêm da API. A web só faz contas de exibição e simulação (fechamento do mês, simulador, aporte sugerido), em centavos inteiros (`lib/decimal.ts`), nunca com `number` sobre dinheiro, e sem gravar nada.
- O contrato é o OpenAPI gerado pela API (`/openapi.json`, só com a documentação ligada); a web usa o cliente `src/lib/api.ts`, com os tipos escritos à mão, e fala só com `/api/*`, repassado pelo Next.
- Toda regra de negócio fica na API (`apps/api/src/carteira/domain`).
