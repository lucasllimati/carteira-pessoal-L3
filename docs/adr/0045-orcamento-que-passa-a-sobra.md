# 0045. Orçamento que passa a sobra e remanejar no mês

- **Status:** aceito
- **Data:** 2026-12-27

## Contexto

O orçamento de cada mês começava do zero: quem gastava menos em Lazer num mês perdia a folga no seguinte. E quando uma categoria estourava, a tela só avisava.

## Decisão

1. **A sobra passa se a pessoa pedir**, por categoria, no orçamento de todo mês (`finance_budgets.carry_from`, o mês em que começou). Soma só o que sobrou desde ali; estourar não vira dívida no mês seguinte.
2. **A sobra é calculada, não gravada.** Corrigir um lançamento antigo corrige a sobra. O valor orçado continua o que a pessoa escreveu, e a tela mostra a sobra à parte.
3. **Mudar o valor de todo mês não reescreve o passado:** com a sobra ligada, os meses fechados guardam o valor antigo como exceção.
4. **Remanejar vale só no mês.** `POST /finance/budgets/move` tira de uma categoria e põe em outra na mesma transação. Só sai o que está livre, e a origem nunca chega a zero.
5. **O normal do gasto** é a média do acumulado de cada dia em até 6 meses fechados com gasto (no mínimo 2). Com menos, a tela não compara.

## Consequências

- Migração 0093 e exportação v71.
- Ler o orçamento de um mês com a sobra ligada soma os gastos desde `carry_from`.
- O remanejamento vira exceção do mês: "Voltar ao de todo mês" desfaz em cada categoria.
