# apps/web/src/components/charts: gráficos

Gráficos próprios, sem biblioteca, seguindo a skill `dataviz`:

- marcas finas, com ponta arredondada de 4 px na linha de base;
- grade tracejada discreta;
- dica no hover e no foco do teclado;
- legenda quando há duas séries;
- uma `<table>` só para leitor de tela com os mesmos números.

Os números chegam prontos para desenhar (`toChartNumber`), e os textos já vêm formatados, ou ocultos, de quem chama. Os gráficos nunca fazem conta com dinheiro para exibir saldo.

| Arquivo            | Para que serve                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `column-chart.tsx` | `ColumnChart`: colunas por mês, com uma série ou duas **divergentes** (`diverging`: a segunda desce abaixo do eixo, na mesma escala, com pelo menos 20% da altura para valores pequenos continuarem visíveis). Teto "redondo" (1, 2, 2,5 ou 5 × 10ⁿ), rótulos do eixo X ancorados no fim (o último mês sempre aparece) e faixa de 4,5 rem à direita para os valores do eixo. Cores por classe de token (`bg-series-1`, `bg-series-2`). Período sem valores mostra "Nada no período."; com só um dos lados (só vendas, por exemplo), cada lado ainda fica com pelo menos 20% da altura. |
| `area-chart.tsx`   | `AreaChart`: linha de 2 px que não distorce com a largura (`vector-effect`) e área translúcida, para uma série no tempo (valor aplicado). Guia vertical e ponto no mês ativo. Com um mês só, mostra o ponto.                                                                                                                                                                                                                                                                                                                                                                           |
| `value-chart.tsx`  | `ValueChart`: duas séries no mesmo eixo de dinheiro, valor de mercado (área com linha, `--series-1`) e valor aplicado (linha, `--series-2`), com legenda sempre visível, guia vertical com os dois pontos, dica com uma linha extra opcional (proventos acumulados), no máximo 4 rótulos no eixo X (cabem em 360 px) e tabela para leitor de tela.                                                                                                                                                                                                                                     |

Cores: `--series-1` (verde) e `--series-2` (âmbar) foram validadas no claro e no escuro (faixa de luminosidade, croma, separação para daltonismo e contraste 3:1). O `--chart` é a cor única das barras de ranking.
