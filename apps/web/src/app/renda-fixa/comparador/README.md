# apps/web/src/app/renda-fixa/comparador: Comparador de renda fixa (`/renda-fixa/comparador`)

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título; `instant = false` porque só aparece com sessão. |
| `comparator-view.tsx` | "Qual rende mais depois do imposto?": valor, data (com atalhos de prazo) e até seis opções; o resultado vai do maior líquido para o menor, com o imposto, a taxa líquida ao ano e o CDB equivalente. |

- A conta vem pronta de `POST /market/fixed-income/compare` (caso [rf-002](../../../../../../docs/fiscal/casos/rf-002-comparador.md)); a tela só monta o pedido e ordena (`lib/fixed-income-compare.ts`).
- Nada é salvo. As taxas iniciais são exemplos, e a tela diz isso. Mudar um campo apaga o resultado antigo.
- Com os valores ocultos, a tela inteira dá lugar ao aviso para mostrar os valores.
