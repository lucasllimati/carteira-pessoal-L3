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

- A web **não calcula** nada financeiro: só exibe o que a API devolve.
- O contrato é o OpenAPI gerado pela API; a web terá um cliente tipado gerado a partir dele.
- Toda regra de negócio fica na API (`apps/api/src/carteira/domain`).
