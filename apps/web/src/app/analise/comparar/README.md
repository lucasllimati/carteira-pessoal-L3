# apps/web/src/app/analise/comparar: aba Comparar (`/analise/comparar`)

Até cinco ativos, da carteira ou de fora, no mesmo gráfico e na mesma tabela. As contas ficam em `lib/compare-assets.ts` e `lib/indicators.ts`.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/analise/comparar` com o título "Comparar dois ativos"; monta `CompareView`. |
| `compare-view.tsx` | `CompareView`: os ativos vêm da URL (`?ativos=ITSA4,WEGE3`; `?a=` e `?b=` dos links antigos; sem nada, os dois maiores da mesma classe). Gráfico em base 100 com ou sem proventos em 1, 2 ou 5 anos e `CompareTable`, com a colocação de cada um por indicador. Só pede com as cotações ligadas. Fonte fora do ar tira só as linhas dela. |
