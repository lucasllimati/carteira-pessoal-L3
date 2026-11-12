# Aplicações no exterior (stocks, REITs, ETFs internacionais)

Base: Lei 14.754/2023, vigente desde 01/01/2024. Status geral: `confirmar` (validar detalhes na lei e na IN regulamentadora).

## Regras a modelar
- Rendimentos de aplicações financeiras no exterior (ganho de capital, dividendos, juros) apurados **anualmente** na declaração de ajuste, alíquota de 15%. Status: confirmar.
- Fim da isenção de R$ 35 mil/mês para venda de ativos no exterior a partir de 2024. Status: confirmar.
- Compensação de perdas com ganhos da mesma categoria (aplicações no exterior) no ano e em anos seguintes. Status: confirmar.
- Crédito do imposto pago no exterior (ex.: retenção de 30% sobre dividendos nos EUA), limitado ao imposto devido no Brasil sobre o mesmo rendimento. Status: confirmar.
- Conversão cambial: **qual PTAX (compra/venda) e qual data** (pagamento, aquisição, alienação) definida pela lei e pela IN. Registrar a resposta aqui com artigo antes de implementar. Status: confirmar.

## Dados necessários por operação
- Data, quantidade, preço em moeda original, taxas, imposto retido no exterior, corretora e país.
- Taxa de câmbio da data exigida pela regra (tabela `fx_rates`).

## Fontes a consultar
- Lei 14.754/2023 (arts. sobre aplicações financeiras no exterior); IN RFB que a regulamenta; Perguntão IRPF vigente.
