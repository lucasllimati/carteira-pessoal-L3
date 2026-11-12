---
paths:
  - "apps/api/src/carteira/domain/tax/**"
  - "apps/api/tests/domain/tax/**"
  - "docs/fiscal/**"
---

# Motor fiscal (IR, DARF, IRPF)

- Antes de mudar regra: carregar a skill `tax-rules` e ler `docs/fiscal/` da regra afetada.
- Toda regra é um objeto versionado com `valid_from`/`valid_to`, fonte legal (lei, IN, artigo) e link oficial.
- Cálculo usa a regra vigente **na data do fato gerador**, nunca a "atual".
- Categorias apuradas separadamente: ações swing trade, day trade, FII/Fiagro, ETF, BDR, exterior (Lei 14.754/2023), renda fixa, fundos.
- Prejuízo acumulado compensado só dentro da mesma categoria; saldo carregado mês a mês e persistido.
- Isenções (ex.: vendas de ações ≤ limite mensal) são regras explícitas com valor e vigência, nunca constante solta.
- IRRF ("dedo-duro") abatido do imposto devido; guardar origem.
- DARF: código de receita, competência, vencimento e arredondamento conforme a regra; valor < mínimo acumula para o mês seguinte.
- Custos (corretagem, emolumentos, liquidação) compõem preço médio/resultado conforme regra documentada.
- Conversão cambial: PTAX e data definidas pela regra (ver `docs/fiscal/`), nunca cotação de mercado.
- Toda saída ao usuário inclui aviso: "Confira com um contador; regras podem mudar."
- Mudança aqui exige: caso novo em `docs/fiscal/casos/`, teste `@pytest.mark.fiscal` e revisão do agente `tax-validator`.
- Em dúvida sobre interpretação: não inventar; registrar a dúvida em `docs/fiscal/duvidas.md` e perguntar ao usuário.
