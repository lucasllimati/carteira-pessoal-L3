# lib/api: o cliente da API por área

As telas importam de `@/lib/api`, que junta tudo. Tipo ou chamada nova entra no arquivo da área.

| Arquivo | O que tem |
| --- | --- |
| `account.ts` | Conta, acesso, aparelhos, avisos, exportação e lixeira. |
| `admin.ts` | Administração (ADR 0033). |
| `analysis.ts` | Evolução, rentabilidade, cotações, fundamentos e lista de acompanhamento. |
| `dollar.ts` | Conta em dólar: conversões, saldo, linha do tempo e a ligação com o banco. |
| `assets.ts` | Cadastro dos ativos, códigos antigos e grupos. |
| `bank.ts` | Open Finance. |
| `budget.ts` | Orçamento, previsões, tendências, recorrentes, sugestões e tetos por etiqueta. |
| `client.ts` | O que toda chamada usa: erros, tempo, leitura da resposta e a carteira ativa. |
| `debts.ts` | Dívidas e faturas de cartão. |
| `family.ts` | Acesso da família e relatórios. |
| `finance.ts` | Contas, lançamentos, categorias, regras, extratos e comprovantes. |
| `holdings.ts` | Renda fixa e outros, previdência, reserva, comparador e resgate. |
| `imports.ts` | Importação de arquivos, notas de corretagem, aluguel e a planilha da carteira. |
| `income.ts` | Proventos. |
| `planning.ts` | Metas, classes, objetivos, aportes, limites, patrimônio e FGTS. |
| `portfolio.ts` | Carteiras, posições, vendas e classes. |
| `review.ts` | Para resolver: conciliação, a receber, caixinhas e fechamento. |
| `payables.ts` | A pagar: o que a pessoa deve a alguém e o lançamento que pagou. |
| `funding.ts` | De onde saiu o dinheiro: as ligações do mês, a ordem das rendas, a origem de um gasto e vários gastos de uma renda. |
| `links.ts` | Fatura contando como gasto e movimentos do extrato para as caixinhas. |
| `notices.ts` | Comunicados oficiais e as marcas da pessoa. |
| `prices.ts` | IPCA por grupo e a cesta fixa da pessoa. |
| `technicals.ts` | Gráfico com indicadores e alertas de preço. |
| `treasury.ts` | Taxas do Tesouro Direto para quem compra. |
| `tax.ts` | Apuração mensal, declaração anual e datas do ano. |
| `trades.ts` | Compras e vendas, conferências, direitos, eventos da B3 e motivos de compra. |
| `schema.json` | Formatos da API, gravados por `scripts/api_schema.py`. Não edite à mão. |
| `schema.test.ts` | Compara cada chamada com o `schema.json`: campo que não existe, nulo esquecido, valor novo. |

**Mudou um schema da API?** Rode `uv run python scripts/api_schema.py`; o `schema.test.ts` diz quais tipos mudar.
