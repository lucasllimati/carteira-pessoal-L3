# Renda variável no Brasil

Status: `confirmar` = validar na fonte oficial antes de implementar.

| Categoria | Alíquota ganho | Isenção | IRRF | Compensação de prejuízo | Status |
|---|---|---|---|---|---|
| Ações, swing trade | 15% | Vendas totais de ações ≤ R$ 20.000 no mês (Lei 11.033/2004, art. 3º, I) | 0,005% sobre o valor de venda | Só com ganhos de swing trade em renda variável comum | confirmar |
| Ações, day trade | 20% | Nenhuma | 1% sobre o resultado positivo do dia | Só com day trade | confirmar |
| FII / Fiagro (ganho na venda) | 20% | Nenhuma | 0,005% | Categoria própria | confirmar |
| ETF de renda variável | 15% | Nenhuma (não entra nos R$ 20 mil) | 0,005% | Com renda variável comum | confirmar |
| BDR | 15% | Nenhuma (entendimento RFB) | 0,005% | Com renda variável comum | confirmar |
| ETF de renda fixa | Tabela própria (Lei 13.043/2014) | n/a | Retido na fonte | n/a | confirmar |

## Mecânica
- Preço médio ponderado por ativo, incluindo custos de compra (corretagem, emolumentos, liquidação), por usuário.
- Venda: resultado = (preço de venda − custos de venda) − PM × quantidade.
- Apuração mensal por categoria; prejuízo acumulado carrega indefinidamente dentro da categoria.
- Eventos: desdobramento/grupamento ajustam quantidade e PM sem alterar custo total; bonificação entra pelo custo informado pela companhia.
- Day trade = compra e venda do mesmo ativo no mesmo dia, mesma corretora.

## Fontes a consultar
- Lei 11.033/2004; IN RFB 1.585/2015; "Perguntas e Respostas IRPF" (Perguntão) do ano vigente.
