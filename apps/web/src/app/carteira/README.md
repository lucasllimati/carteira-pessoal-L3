# apps/web/src/app/carteira: Posições (`/carteira`)

| Arquivo              | Para que serve                                                                                                                                                                                                                                                                                                      |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`           | Rota `/carteira` (componente de servidor): título da página e a visão de posições.                                                                                                                                                                                                                                  |
| `positions-view.tsx` | Componente cliente: uma tabela por moeda ("Ativos no Brasil", "Ativos no exterior") com quantidade, preço médio, custo e % da carteira; com cotações, também cotação (com variação do dia), valor atual e resultado em valor e %. Abaixo, a tabela de vendas realizadas. Sem dados, mostra o convite para importar. |

- Os dados vêm do `PortfolioProvider` (último arquivo importado nesta aba).
- Tabelas largas rolam horizontalmente no celular; ganho/perda com cor e seta.
