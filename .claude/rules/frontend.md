---
paths:
  - "apps/web/**"
---

# Frontend (Next.js 16 / React 19)

- Next 16 tem APIs novas: antes de usar API do Next que não está no código, ler `apps/web/node_modules/next/dist/docs/`.
- Server Components por padrão; `"use client"` só onde há estado/interação.
- Dados da API via cliente tipado gerado do OpenAPI (`packages/api-client`); nada de `fetch` solto com tipos à mão.
- Dinheiro: só via `lib/format.ts` (`formatMoney`), recebendo string decimal; nunca `toFixed` ou conta com float para exibir saldo.
- Modo "ocultar valores" (olho) respeitado em todo componente que mostra valor.
- Todo componente de dados tem estados: carregando (skeleton), vazio (com ação), erro (com retry).
- Mobile-first: layout funciona em 360 px; tabelas largas viram cards ou rolagem horizontal contida.
- Acessibilidade: contraste AA, foco visível, `aria-label` em ícones, gráficos com tabela/resumo textual alternativo.
- Cores semânticas por token (positivo/negativo/neutro), nunca hex solto; nunca só cor para indicar ganho/perda (usar sinal e ícone).
- Gráficos: carregar a skill `dataviz` antes de criar.
- Textos de UI em pt-BR, revisados com `design:ux-copy` quando forem mensagens de erro ou vazio.
- Nada de dado sensível em `localStorage`; só preferências de UI.
- Componentes base: shadcn/ui em `components/ui/`; componentes de domínio em `components/<dominio>/`.
