# app/analise/grafico: gráfico com indicadores (`/analise/grafico`)

O preço de um ativo da carteira ou acompanhado, com médias, bandas de Bollinger, IFR e as compras e vendas da pessoa, e os alertas de preço ([ADR 0062](../../../../../../docs/adr/0062-grafico-e-alertas-de-preco.md)). `?ativo=PETR4` abre direto num ativo. Descreve o preço; não recomenda e não envia ordem.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/analise/grafico`. |
| `chart-view.tsx` | `ChartView`: a lista de ativos, o gráfico e os alertas. |
| `technical-card.tsx` | `TechnicalCard`: o período, o gráfico do preço, o IFR e a leitura das médias. |
| `alerts-card.tsx` | `AlertsCard`: criar, ver quais chegaram e excluir alertas. |
| `cards.test.tsx` | Os dois quadros, com valores ocultos, sem preço e com alerta que chegou. |
