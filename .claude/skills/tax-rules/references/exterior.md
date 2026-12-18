# Aplicações no exterior (stocks, REITs, ETFs internacionais)

Base: [Lei 14.754/2023](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/Lei/L14754.htm), vigente desde 01/01/2024 (art. 49), e [IN RFB 2.180/2024](https://www.normaslegais.com.br/legislacao/instrucao-normativa-rfb-2180-2024.htm). Texto lido em 18/12/2026.

Implementado em `apps/api/src/carteira/domain/tax/foreign.py` (caso `docs/fiscal/casos/exterior-001-apuracao-anual.md`), mostrado na aba **Exterior (anual)** do Imposto.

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
  - Status: regra **confirmada**; a condição para os EUA é `confirmar` (dúvida 28). Até lá, o total a pagar fica sem o desconto e o valor com ele vem à parte.
- **Conversão cambial:**
  - cotação de fechamento de venda do BCB (a PTAX, série 1 do SGS) na data do fato gerador (art. 15; IN, art. 57);
  - custo na data da compra e venda na data da venda (decisão do dono em 18/12/2026, dúvida 1);
  - imposto pago lá fora pela PTAX de compra (série 10813);
  - dia sem cotação: a última publicada até 7 dias antes (dúvida 27).
  - Status: **confirmada**.

## O que fica de fora

- **Cripto, renda fixa e conta em dólar:** regras próprias; aparecem na aba como "fora desta conta".
- **Bens e Direitos do exterior:** o código (03.01 com o país ou 04.99) é a dúvida 10, e o custo em reais em 31/12 ainda não é calculado.
- **Entidades controladas** (arts. 5º a 8º): o app não modela.
- **Proventos estimados (Yahoo):** não entram, como no IRPF (caso irpf-005).
- **Proventos com pagamento depois de hoje:** entram quando recebidos (regime de caixa).
- **Custo de antes de 2024 e a opção de atualização dos bens:** dúvida 29.

## Dados por operação

- **Negócios:** data, quantidade, preço e custos em dólar.
- **Proventos em dólar:** o valor recebido e, se lançado à mão, o imposto retido lá fora (o bruto é o recebido mais o retido).
