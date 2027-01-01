# apps/web/src/app/renda-fixa/comparador: Comparador de renda fixa (`/renda-fixa/comparador`)

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título; `instant = false` porque só aparece com sessão. |
| `comparator-view.tsx` | "Qual rende mais depois do imposto?": valor, data (com atalhos de prazo), até seis opções e o cenário de juros e inflação. Refaz a conta 400 ms depois da última mudança. |
| `compare-result.tsx` | `CompareResult`: do maior líquido para o menor, com a barra do que rende e do imposto e a diferença contra a opção de referência; o gráfico por data de resgate, quem fica na frente em cada trecho e a tabela de prazos. |
| `compare-result.test.tsx` | A diferença, a troca de liderança e o destaque de cada prazo. |

- A conta vem pronta de `POST /market/fixed-income/compare` (caso [rf-002](../../../../../../docs/fiscal/casos/rf-002-comparador.md)); a tela só monta o pedido e ordena (`lib/fixed-income-compare.ts`).
- Nada é salvo. As taxas iniciais são exemplos, e a tela diz isso. O resultado antigo fica na tela até o novo chegar.
- Com os valores ocultos, a tela inteira dá lugar ao aviso para mostrar os valores.
