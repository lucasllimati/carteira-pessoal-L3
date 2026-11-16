# apps/web/src/app/carteira: Posições (`/carteira`)

| Arquivo              | Para que serve                                                                                                                                                                                                                                                                                                      |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`           | Rota `/carteira` (componente de servidor): título da página e a visão de posições.                                                                                                                                                                                                                                  |
| `positions-view.tsx` | Componente cliente: uma tabela por moeda ("Ativos no Brasil", "Ativos no exterior") com quantidade, preço médio, custo e % da carteira; com cotações, também cotação (com variação do dia), valor atual e resultado em valor e %. Abaixo, a tabela de vendas realizadas. Sem dados, mostra o convite para importar. |

- Os dados vêm do `PortfolioProvider` (carteira salva do usuário logado).
- Seções "No Brasil" e "No exterior", e "Vendas". No celular cada ativo e cada venda vira um cartão (valor atual, quantidade e preço médio, resultado e % da carteira), sem rolagem lateral; a partir de `md`, tabela. Ganho/perda com cor, seta e texto.
