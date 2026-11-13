# apps/web/src/lib: utilitários

| Arquivo          | Para que serve                                                                                                                                                                                                                                                                            |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `api.ts`         | Cliente da API: tipos da prévia da carteira (`PortfolioPreview`, `Position`, `Sale`, `CurrencySummary`), `previewPortfolio(file)` (POST em `/api/portfolio/preview`, com mensagens de erro em pt-BR) e `TEMPLATE_URL`. Chama `/api/*`, que o Next repassa para a API (`next.config.ts`).  |
| `format.ts`      | Único ponto de formatação: `formatMoney(amount, currency, hidden)` (pt-BR, BRL/USD), `formatQuantity`, `formatDate` (data ISO → dd/mm/aaaa sem deslocar o dia) e `isNegative`. Recebe valores como **string decimal** da API; com `hidden=true` devolve `•••••` (modo "ocultar valores"). |
| `format.test.ts` | Testes Vitest de todas as funções de `format.ts`.                                                                                                                                                                                                                                         |

Regra: nunca formate moeda direto no componente, e nunca faça conta financeira na web; os totais vêm prontos da API.
