# apps/web/src: código da aplicação web

| Pasta | Para que serve                                                                                 |
| ----- | ---------------------------------------------------------------------------------------------- |
| `app` | Rotas do App Router: cada pasta é um segmento de URL; `layout.tsx` e `page.tsx` são especiais. |
| `lib` | Funções utilitárias sem UI (formatação de dinheiro, cliente da API). Testadas com Vitest.      |

Planejadas: `components/ui` (base shadcn/ui) e `components/<domínio>` (carteira, proventos, IR, finanças).
