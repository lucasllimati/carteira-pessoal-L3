# /em-dia: "Tudo em dia?"

Uma tela só com a última leitura de cada fonte e o que fazer com a que parou.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título |
| `load.ts` | `loadSources` lê cada fonte por si (uma que falhe não esconde as outras) e `checkSources` diz como está; Pendências usa os dois |
| `freshness-view.tsx` | `FreshnessView` e a lista `FreshnessList` |

As regras (quantos dias cada fonte pode ficar sem leitura) estão em `lib/freshness.ts`. Não mostra valores.
