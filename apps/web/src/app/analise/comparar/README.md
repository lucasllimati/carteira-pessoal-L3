# apps/web/src/app/analise/comparar: aba Comparar (`/analise/comparar`)

Dois ativos da carteira na mesma tabela. As contas ficam em `lib/compare-assets.ts`.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/analise/comparar` com o título "Comparar dois ativos"; monta `CompareView`. |
| `compare-view.tsx` | `CompareView`: escolhe o par pela URL (`?a=&b=`; sem ela, os dois maiores da mesma classe) e junta carteira, balanço ou informe da CVM e rentabilidade de 12 meses. Fonte fora do ar tira só as linhas dela. |
