# Dúvidas fiscais em aberto

| # | Tema | Dúvida | Status |
|---|---|---|---|
| 1 | Exterior | Qual PTAX (compra/venda) e qual data usar na conversão de custo, venda e dividendos (Lei 14.754/2023 e IN regulamentadora) | aberta |
| 2 | Proventos | Impacto da tributação de dividendos elevados (reforma do IR da renda, vigência 2026) no relatório anual | aberta |
| 3 | BDR | Tratamento dos dividendos de BDR (carnê-leão mensal ou outra regra vigente) | aberta |
| 4 | Preço médio | Confirmar na IN RFB 1.585/2015 e no Perguntão vigente que corretagem, emolumentos e taxa de liquidação entram no custo de aquisição e são abatidos do valor de venda, como o motor de posição já faz (`SaleResult.profit`) | aberta |
| 5 | Day trade | Regra de separação de day trade (quantidade casada no dia, preço médio do dia, efeito no preço médio do swing trade) antes de liberar compra e venda no mesmo dia, hoje recusadas | aberta |
| 6 | Eventos | Frações em grupamentos não divisíveis (leilão de frações: crédito em dinheiro e baixa de custo) e custo de bonificações. **Implementado provisoriamente (2026-11-18):** o leilão de fração entra como venda da fração (baixa o custo proporcional; resultado realizado) e a bonificação entra pelo custo por ação que a pessoa informa (Lei 9.249/1995, art. 10, § 1º: custo = valor capitalizado atribuído pela companhia; o extrato da B3 não traz), com custo pendente até lá. Falta confirmar no Perguntão/IN RFB 1.585/2015 a classificação do leilão de frações antes do motor de IR usar esses resultados | parcial |
