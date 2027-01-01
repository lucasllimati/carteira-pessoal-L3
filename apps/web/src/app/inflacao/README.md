# app/inflacao: inflação dos preços (`/inflacao`)

Aba de Patrimônio. Quanto os preços subiram no país, no gasto da pessoa e numa cesta fixa dela ([ADR 0061](../../../../../docs/adr/0061-inflacao-dos-precos.md)). "Sua inflação", em Finanças → Tendências, é outra conta: quanto o gasto mudou.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/inflacao`. |
| `inflation-view.tsx` | `InflationView`: carrega as duas partes, cada uma por si. |
| `price-groups-card.tsx` | "Quanto os preços subiram": IPCA, "No seu bolso" e a tabela por grupo com os dois pesos. |
| `basket-card.tsx` | "Sua cesta": variação, gráfico e a lista de produtos com os preços anotados. |
| `price-form.tsx` | `PriceForm`: anota um preço, de um produto novo ou da lista. |
| `inflation-cards.test.tsx` | Os dois quadros, com valores ocultos, sem resposta do IBGE e com a cesta vazia. |
