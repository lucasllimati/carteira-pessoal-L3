# apps/web/src/components/charts: gráficos

Gráficos próprios, sem biblioteca, seguindo a skill `dataviz`:

- marcas finas, com ponta arredondada de 4 px na linha de base;
- grade tracejada discreta;
- dica no hover e no foco do teclado;
- legenda quando há duas séries;
- uma `<table>` só para leitor de tela com os mesmos números.

Os números chegam prontos para desenhar (`toChartNumber`), e os textos já vêm formatados, ou ocultos, de quem chama. Os gráficos nunca fazem conta com dinheiro para exibir saldo. Os dois gráficos têm uma tabela para leitor de tela dentro de um `div` com `sr-only`: a tabela sozinha ignora a largura de 1 px e empurraria a página para os lados em 360 px.

| Arquivo            | Para que serve                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `column-chart.tsx` | `ColumnChart`: colunas por mês, com uma série ou duas **divergentes** (`diverging`: a segunda desce abaixo do eixo, na mesma escala, com pelo menos 20% da altura para valores pequenos continuarem visíveis). Teto "redondo" (1, 2, 2,5 ou 5 × 10ⁿ), rótulos do eixo X ancorados no fim (o último mês sempre aparece; em tela estreita, metade deles) e faixa de 4,5 rem à direita para os valores do eixo. Cores por classe de token (`bg-series-1`, `bg-series-2`). Período sem valores mostra "Nada no período."; com só um dos lados (só vendas, por exemplo), cada lado ainda fica com pelo menos 20% da altura.                                  |
| `value-chart.tsx`  | `ValueChart`: duas séries no mesmo eixo de dinheiro, valor de mercado (área com linha, `--series-1`) e valor aplicado (linha, `--series-2`), com legenda sempre visível, guia vertical com os dois pontos, dica com uma linha extra opcional (proventos acumulados), no máximo 4 rótulos no eixo X (cabem em 360 px) e tabela para leitor de tela. Feito para séries longas (um ponto por pregão): um único alvo com papel de slider (o ponteiro escolhe o dia mais próximo; setas andam um pregão, PageUp/PageDown um mês, Home/End as pontas), rótulos do eixo por posição e tabela do leitor de tela com um ponto por mês quando passa de 60 pontos. |

Cores: `--series-1` (verde) e `--series-2` (âmbar) foram validadas no claro e no escuro (faixa de luminosidade, croma, separação para daltonismo e contraste 3:1). O `--chart` é a cor única das barras de ranking.
