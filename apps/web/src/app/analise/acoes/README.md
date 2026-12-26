# apps/web/src/app/analise/acoes: aba Ações (`/analise/acoes`)

As ações da pessoa lado a lado. As contas ficam em `lib/stock-panel.ts` e `lib/company-report.ts`; o lucro e o patrimônio vêm da CVM (`GET /market/company-reports`).

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/analise/acoes` com o título "Ações"; monta `StocksView`. |
| `stocks-view.tsx` | `StocksView`: tabela (cartões no celular) com valor, P/L, P/VP, lucro sobre o patrimônio e proventos de 12 meses sobre o preço, com ordem por coluna. Embaixo dela, o dia do balanço e por que falta algum número. Depois, a rentabilidade só das ações contra os índices. |
| `stocks-view.test.tsx` | Testes de marcação: números, prejuízo, sem balanço, sem cotações e valores ocultos. |
