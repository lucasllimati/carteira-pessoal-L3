# Aplicações no exterior (stocks, REITs, ETFs internacionais)

Base: Lei 14.754/2023, vigente desde 01/01/2024. Status geral: `confirmar` (validar detalhes na lei e na IN regulamentadora).

## Regras a modelar
- Rendimentos de aplicações financeiras no exterior (ganho de capital, dividendos, juros) apurados **anualmente** na declaração de ajuste, alíquota de 15%. Status: confirmar.
- Fim da isenção de R$ 35 mil/mês para venda de ativos no exterior a partir de 2024. Status: confirmar.
- Compensação de perdas com ganhos da mesma categoria (aplicações no exterior) no ano e em anos seguintes. Status: confirmar.
- Crédito do imposto pago no exterior (ex.: retenção de 30% sobre dividendos nos EUA), limitado ao imposto devido no Brasil sobre o mesmo rendimento. Status: confirmar.
- Conversão cambial (fonte lida em 2026-12-18, falta a confirmação do dono; dúvida 1 em `docs/fiscal/duvidas.md`):
  - Regra geral: "cotação de fechamento da moeda estrangeira divulgada, para venda, pelo Banco Central do Brasil, para a data do fato gerador" ([Lei 14.754/2023, art. 15](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/Lei/L14754.htm); [IN RFB 2.180/2024, art. 57](https://www.normaslegais.com.br/legislacao/instrucao-normativa-rfb-2180-2024.htm)). A IN não usa a palavra PTAX; a cotação de fechamento do BCB é a PTAX.
  - Imposto pago no exterior: cotação de fechamento **para compra**, do dia do pagamento do imposto (lei, art. 4º, § 2º; IN, art. 12, § 3º).
  - Quando entra: rendimentos "efetivamente percebidos", pelo regime de caixa (lei, art. 3º, § 2º; IN, art. 10, parágrafo único); a variação cambial do principal entra no resgate, na alienação ou na liquidação.
  - Não está escrito: a data de conversão do **custo de aquisição** de ações e ETFs. Leitura proposta: custo em reais na data da compra e valor de venda na data da venda, ambos pela cotação de venda, com a variação cambial dentro do ganho (lei, art. 3º, § 1º, II). Status: confirmar com o dono (e, se possível, com as perguntas e respostas da Receita sobre a Lei 14.754).

## Dados necessários por operação
- Data, quantidade, preço em moeda original, taxas, imposto retido no exterior, corretora e país.
- Taxa de câmbio da data exigida pela regra (tabela `fx_rates`).

## Fontes a consultar
- Lei 14.754/2023 (arts. sobre aplicações financeiras no exterior); IN RFB que a regulamenta; Perguntão IRPF vigente.
