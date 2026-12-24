# Aplicações no exterior (stocks, REITs, ETFs internacionais)

Base: [Lei 14.754/2023](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/Lei/L14754.htm), vigente desde 01/01/2024 (art. 49), e [IN RFB 2.180/2024](https://www.normaslegais.com.br/legislacao/instrucao-normativa-rfb-2180-2024.htm). Texto lido em 18/12/2026.

Implementado em `apps/api/src/carteira/domain/tax/foreign.py` (casos `docs/fiscal/casos/exterior-001-apuracao-anual.md`, `exterior-002-bens-e-direitos.md` e `exterior-003-compra-e-venda-no-mesmo-dia.md`), mostrado na aba **Exterior (anual)** do Imposto.

## Regras

- **Alíquota e base:**
  - 15% sobre a parcela anual dos rendimentos, no ajuste anual, "sem nenhuma dedução da base de cálculo" (art. 2º, § 1º);
  - não há faixa de isenção, e a isenção de R$ 35 mil/mês acabou.
  - Status: **confirmada**.
- **Rendimentos:**
  - entram o ganho na venda de ações de entidades não controladas em bolsa, os dividendos e a variação cambial (art. 3º, § 1º);
  - pelo regime de caixa, isto é, quando efetivamente recebidos (art. 3º, § 2º; IN, art. 10).
  - Status: **confirmada**.
- **Perdas:**
  - compensam rendimentos do mesmo ano;
  - o que sobra vai para os anos seguintes, uma única vez (art. 9º, §§ 2º e 3º).
  - Status: **confirmada**.
- **Imposto pago no exterior:**
  - deduz até "a diferença entre o IRPF calculado com a inclusão do respectivo rendimento e o IRPF devido sem a sua inclusão" (art. 4º, § 1º);
  - é convertido pela cotação de compra do dia do pagamento (§ 2º);
  - não deduz se puder ser devolvido lá fora (§ 3º) e não passa para outro ano (§ 4º);
  - só vale com acordo ou reciprocidade (caput, I e II).
  - Status: **confirmada**. EUA: abate, por decisão do dono em 18/12/2026 (dúvida 28).
- **Conversão cambial:**
  - cotação de fechamento de venda do BCB (a PTAX, série 1 do SGS) na data do fato gerador (art. 15; IN, art. 57);
  - custo na data da compra e venda na data da venda (decisão do dono em 18/12/2026, dúvida 1);
  - imposto pago lá fora pela PTAX de compra (série 10813);
  - dia sem cotação: a última disponível, até 7 dias antes (decisão do dono, dúvida 27).
  - Status: **confirmada**.
- **Compra e venda no mesmo dia:**
  - não há day trade no exterior: 15% no ajuste anual como qualquer venda;
  - a venda sai primeiro do que já havia e só depois das compras do dia, pelo custo médio delas (caso exterior-003).
  - a média ponderada dos custos por espécie é a regra geral ([Lei 7.713/1988](https://www2.camara.leg.br/legin/fed/lei/1988/lei-7713-22-dezembro-1988-372153-publicacaooriginal-1-pl.html), art. 16, § 2º), que não diz a ordem dentro do dia;
  - Status: **decisão do app, sem fonte** (dúvida 33, falta o dono confirmar).

## Bens e Direitos

- Grupo 03, código 01, com o país; custo em reais somando cada compra pela PTAX de venda do dia (decisão do dono, dúvida 10; caso exterior-002). Fica na aba Exterior, com o dólar ao lado. ETF e REIT: aviso de conferir o código. Status: **decisão do dono**.

## O que fica de fora

- **Cripto, renda fixa e conta em dólar:** regras próprias; aparecem na aba como "fora desta conta".
- **Entidades controladas** (arts. 5º a 8º): o app não modela.
- **Proventos estimados (Yahoo):** não entram, como no IRPF (caso irpf-005). A estimativa em dólar já desconta os 30% retidos nos EUA (caso exterior-004, dúvida 34).
- **Proventos com pagamento depois de hoje:** entram quando recebidos (regime de caixa).
- **Opção de atualização dos bens (Lei 14.754/2023):** o dono não optou (dúvida 29); custo pela PTAX de cada compra.

## Dados por operação

- **Negócios:** data, quantidade, preço e custos em dólar.
- **Proventos em dólar:** o valor recebido e, se lançado à mão, o imposto retido lá fora (o bruto é o recebido mais o retido).
