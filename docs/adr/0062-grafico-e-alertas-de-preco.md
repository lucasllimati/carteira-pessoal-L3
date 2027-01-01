# 0062. Gráfico com indicadores e alertas de preço, sem ordem de compra

- **Status:** aceito
- **Data:** 2027-01-01
- **Decisores:** dono do projeto, que pediu algo parecido com o TradingView: lista de ativos, períodos, análise técnica e alertas.

## Contexto

O app já guarda o fechamento diário de cada ativo (ADR 0006), mas só o usa em gráficos pequenos e na faixa de preço. O preço teto avisa quando um acompanhado cai; não há aviso de alta, nem de mais de um preço por ativo.

## Decisão

1. **Gráfico próprio** em `/analise/grafico`, sobre o fechamento guardado: médias de 20, 50 e 200 pregões, bandas de Bollinger (20, 2), IFR de 14 (Wilder) e as compras e vendas da pessoa. Períodos de 1 mês a 3 anos.
2. **A conta é do servidor**, em `Decimal`, com 320 dias de folga antes do período para a média de 200 já existir.
3. **Salto de 30% ou mais num pregão** recomeça o gráfico dali: o preço é o da época, sem ajuste, e uma média dos dois lados de um desdobramento mentiria. A tela diz que fez isso.
4. **Alertas** (`price_alerts`, migração 0119): subir ou cair até um preço, até 100 por pessoa. Chegou = algum fechamento guardado desde a criação, ou a cotação de agora. Aparecem na Visão geral; no celular, na conferência diária de quem ligou os avisos de preço, uma vez por alerta e sem o valor no texto.
5. **Só ativos da carteira, acompanhados ou com alerta** abrem no gráfico (outro = 404): o cache de preços é de todos da instalação e não revela o que outra pessoa consultou.
6. **Não compra nem vende** e não diz o que fazer: os textos descrevem o que o preço já fez.

## Alternativas

| Alternativa | Por que não |
| --- | --- |
| Widget do TradingView | Roda código de terceiro na página, conta a ele o que a pessoa olha e exige abrir a CSP. |
| Enviar ordens à corretora | Risco alto de erro com dinheiro de verdade, credencial de negociação guardada, e as corretoras de varejo não têm API pública para isso. |
| Candles e volume | O cache só tem o fechamento. Exige guardar mais três preços por dia; fica para se fizer falta. |
| Alerta em tempo real | A cotação gratuita vem com atraso e o app não fica ligado o dia todo. |

## Consequências

- **Positivas:** um lugar para acompanhar vários ativos, com aviso de alta e de queda.
- **Negativas:** um toque no meio do dia, com volta antes do fechamento, só é visto se o app estiver aberto na hora.
- **Revisar quando:** houver fonte com abertura, máxima e mínima confiáveis.
