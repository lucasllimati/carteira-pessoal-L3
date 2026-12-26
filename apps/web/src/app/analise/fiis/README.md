# apps/web/src/app/analise/fiis: aba FIIs (`/analise/fiis`)

Os fundos imobiliários da pessoa lado a lado. As contas ficam em `lib/fund-panel.ts`; os dados públicos vêm da CVM (`GET /market/fund-reports` e `GET /market/fund-averages`).

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/analise/fiis` com o título "FIIs"; monta `FundsView`. |
| `funds-view.tsx` | No topo, "Avisos dos fundos" (`components/fund-alerts-card.tsx`). `FundsView`: tabela (cartões no celular) com valor, P/VP de hoje e médio, rendimento por cota em 12 meses sobre o preço, vacância, cotistas e valor patrimonial em 12 meses, com ordem por coluna. Sem cotações, os números que dependem do preço ficam em branco. Embaixo, a rentabilidade só dos FIIs contra o IFIX. |
| `funds-view.test.tsx` | Testes de marcação: números do fundo, vacância duvidosa, sem cotações e valores ocultos. |
