# apps/web/src/app: rotas (App Router)

| Arquivo       | Para que serve                                                                                                                                                |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `layout.tsx`  | Layout raiz de todas as páginas: `<html lang="pt-BR">`, fontes Geist (baixadas no build e servidas pelo próprio app) e metadados (título "Carteira Pessoal"). |
| `page.tsx`    | Página inicial `/`, por enquanto um placeholder da fundação.                                                                                                  |
| `globals.css` | Estilos globais: importa o Tailwind e define os tokens de cor claro/escuro (`--background`, `--foreground`).                                                  |
| `favicon.ico` | Ícone da aba do navegador.                                                                                                                                    |

Novas rotas: crie uma pasta com `page.tsx` (ex.: `carteira/page.tsx` → `/carteira`). Componentes de servidor por padrão; `"use client"` só onde houver interação.
