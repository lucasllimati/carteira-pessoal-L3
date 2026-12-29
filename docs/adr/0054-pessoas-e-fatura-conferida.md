# 0054. Extrato por pessoa, divisão de sempre e fatura conferida

- **Status:** aceito
- **Data:** 2026-12-28

## Contexto

O dono divide gastos com outras pessoas e usa cartões que outros também usam. Faltava ver o histórico de cada pessoa, parar de dividir sempre os mesmos gastos à mão e saber se a fatura do app bate com a do banco.

## Decisão

1. **A devolução guarda quem pagou** (`finance_reimbursements.who`, cifrado). O extrato é todo derivado: para cada pessoa, gastou menos pagou é o que falta.
2. **Devolução antiga, sem nome,** é de quem tinha o gasto inteiro, se era uma pessoa só. Com várias, ou numa devolução da loja no cartão, fica de fora dos dois lados: não se inventa quem pagou.
3. **A divisão de sempre** (`finance_split_rules`) vale para uma loja, um cartão ou os dois; ganha a mais específica. Age no que é importado depois dela e, no que já está lançado, só quando a pessoa manda, com a contagem antes. Não toca no que já foi dividido, ligado, fora dos totais, transferência, outra moeda ou mês fechado.
4. **A fatura é conferida pelo total que a pessoa digita** (`finance_invoice_checks`). O app mostra a diferença e os lançamentos com aquele valor, sem corrigir nada.
5. **Estorno:** no mesmo cartão, até 60 dias depois, com a loja no texto e sem passar do valor, o app sugere a compra. Só o OK da pessoa liga.

## Consequências

- Migração 0106 e exportação v83.
- O avulso pago em partes sem o acerto (antes ou depois) mostra só o que falta: as partes não têm registro.
- O teto de lembretes subiu de 300 para 3.000, porque o pago fica guardado.
