# apps/web/src/app/exterior: exterior e dólar

Rota `/exterior`, aba de Posições. Dados de `/dollar-account` ([ADR 0056](../../../../../docs/adr/0056-conta-em-dolar.md)).

| Arquivo | Papel |
| --- | --- |
| `page.tsx` | Rota e título. |
| `exterior-view.tsx` | Os números do topo, o "Ganho de verdade", a lista de conversões e a ligação com o banco. Faltando conversão, diz quanto falta em vez de mostrar um resultado errado. |
| `conversion-form.tsx` | O comprovante: o que saiu, o que chegou, IOF e taxa, com a prévia do preço de cada dólar. |
| `dollar-chart.tsx` | O gráfico: valor, preço do dólar ou taxas e impostos, uma medida por eixo, com cada linha ligando e desligando. |
| `exterior-view.test.tsx` | Testes Vitest da tela. |
