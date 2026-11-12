# apps/web/src/lib: utilitários

| Arquivo          | Para que serve                                                                                                                                                                                                       |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `format.ts`      | `formatMoney(amount, currency, hidden)`: único ponto de formatação de dinheiro (pt-BR, BRL/USD). Recebe o valor como **string decimal** vinda da API e, com `hidden=true`, devolve `•••••` (modo "ocultar valores"). |
| `format.test.ts` | Testes Vitest do `formatMoney`: formato `R$ 1.234,56` e modo oculto.                                                                                                                                                 |

Regra: nunca formate moeda direto no componente; use `formatMoney`.
