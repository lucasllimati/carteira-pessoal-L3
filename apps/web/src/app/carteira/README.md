# apps/web/src/app/carteira: Posições (`/carteira`)

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/carteira` (componente de servidor): título da página e a visão de posições. |
| `positions-view.tsx` | Componente cliente: primeiro **Ativos** numa tabela só, com os totais do que a lista mostra logo abaixo dos filtros (valor atual, investido, resultado pela cotação e proventos recebidos; `positionTotals`, seguem o filtro); a **alocação por classe** com metas e plano de aporte (`ClassAllocation`) vem depois da lista, antes das vendas. Na tabela: moeda, chips de classe com contagem (Todas, Ações, FIIs…), busca por código, ordem (valor, código, resultado, com proventos, queda do dia, distância do PM, falta para a meta) e as visões **Resultado** e **Balanceamento**. Com uma classe escolhida, o Balanceamento mostra o botão das metas dos ativos dela (e o aviso quando não somam 100%). Filtro sem resultado: botão **Limpar filtros**. Abaixo, as vendas. Carregando: esqueleto; sem dados, o convite para importar. |
| `result-view.tsx` | Visão **Resultado** (cartões no celular, tabela a partir de `md`): quantidade e preço médio, cotação com a variação do dia em % e em dinheiro, valor aplicado, valor de mercado, resultado e **com proventos** (valor e %, com o total de proventos do ativo). Sem cotações, valor aplicado e proventos recebidos. Com todas as classes na tabela, a classe aparece embaixo do código (`showClass`). |
| `balance-view.tsx` | Visão **Balanceamento**: valor atual, % na classe, meta do ativo, quanto falta ou sobra até ela ("faltam R$ X" / "R$ X acima"), preço teto com a distância ("X% abaixo do teto"), seletor de classe (salva na hora) e o botão **Preço teto**. Com todas as classes na tabela, a classe aparece embaixo do código (`showClass`). Com mais de uma carteira, o seletor de classe avisa (rótulo acessível e dica) que a classe vale para todas as carteiras da pessoa. |
| `shared.tsx` | Classes das células (`th`, `td`) e o selo "custo a informar" usados nas duas visões e nas vendas. |

- Os dados vêm do `PortfolioProvider` (carteira salva do usuário logado).
- Seções "Ativos" (uma tabela, uma moeda por vez) e "Vendas". No celular cada ativo e cada venda vira um cartão (valor atual, quantidade e preço médio, resultado e % da carteira), sem rolagem lateral; a partir de `md`, tabela. Ganho/perda com cor, seta e texto.
