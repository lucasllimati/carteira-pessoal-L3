# carteira.domain.portfolio: carteira derivada do ledger

| Arquivo | Para que serve |
|---|---|
| `position.py` | `build_portfolio(lançamentos)` processa o ledger e devolve `PortfolioState` com as posições abertas (`Position`: quantidade, custo total e `average_cost`) e os resultados realizados (`SaleResult`: quantidade, valor líquido da venda `proceeds`, custo baixado `cost_basis` e `profit`). |

## Regras do `build_portfolio`

| Lançamento | Efeito |
|---|---|
| Compra | Quantidade += q; custo total += preço × q + custos da operação |
| Venda | Exige posição suficiente (venda a descoberto não é suportada). O preço médio **não muda**: baixa o custo proporcional (custo total × q ÷ quantidade) e registra o resultado = (preço × q − custos) − custo baixado. Vender tudo baixa o custo exato e fecha a posição. |
| Desdobramento/grupamento | Quantidade × fator; custo total mantido (o preço médio se ajusta sozinho). Sem posição, é ignorado. |

- **Ordem:** por data; na mesma data, eventos corporativos (data-ex) vêm antes das negociações; empates mantêm a ordem de entrada.
- **Moeda:** cada ticker tem uma única moeda; misturar dispara `CurrencyMismatchError`.
- **Precisão:** tudo em `Decimal` com precisão cheia; arredondamento só na exibição.

## Invariantes verificadas por teste de propriedade

- Comprar e vender tudo fecha a posição e consome exatamente todo o custo comprado.
- Venda parcial preserva o preço médio.
- Custo restante + custo baixado nas vendas = custo total comprado.
- Desdobramento escala a quantidade e preserva o custo total.
- A ordem das compras no mesmo dia não muda a posição.
