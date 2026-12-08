# apps/web/src: código da aplicação web

| Pasta | Para que serve |
| --- | --- |
| `app` | Rotas do App Router: cada pasta é um segmento de URL; `layout.tsx` e `page.tsx` são especiais. |
| `components` | Componentes compartilhados entre telas (moldura do app, cartões, formulários, gráficos em `components/charts`). |
| `lib` | Funções utilitárias sem UI (formatação de dinheiro, cliente da API em `api.ts`, cálculos das telas). Testadas com Vitest. |

Sem biblioteca de componentes (shadcn/ui não foi adotado): estilos com Tailwind e os tokens de `app/globals.css`.
