# apps/web/src/app/carteira: tela "Minha carteira" (`/carteira`)

| Arquivo                 | Para que serve                                                                                                                                                                                                                                                                                                                                              |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`              | Rota `/carteira` (componente de servidor): define o título e renderiza a prévia.                                                                                                                                                                                                                                                                            |
| `portfolio-preview.tsx` | Componente cliente: área de arrastar/escolher arquivo, link para o modelo CSV, botão "Ocultar valores", e os estados vazio (instruções da B3), carregando, erro e resultado. O resultado mostra o resumo por moeda, a tabela de posições, a de vendas realizadas (lucro/prejuízo com cor **e** seta, mais texto para leitor de tela) e as linhas ignoradas. |

- Nada é gravado: cada envio recalcula a carteira na API.
- Tabelas largas rolam horizontalmente no celular.
- Valores sempre via `formatMoney`/`formatQuantity` (`lib/format.ts`).
