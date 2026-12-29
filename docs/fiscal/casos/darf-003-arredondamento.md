# darf-003: Arredondamento do lado seguro

- Fonte: Nenhuma fonte oficial define o modo (dúvida 16); a dispensa de R$ 1,00 compara o valor sem arredondar ([Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, § 4º)
- Vigência aplicável: Decisão conservadora até haver fonte.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_rounding_stays_on_the_safe_side

## Entrada

| data       | operação | ativo | valor        | resultado |
| ---------- | -------- | ----- | ------------ | --------- |
| 10/02/2026 | venda    | ação  | R$ 30.100,00 | R$ 10,30  |
| 10/03/2026 | venda    | ação  | R$ 20.005,00 | R$ 0,00   |

## Cálculo

1. Imposto: 15% × R$ 10,30 = R$ 1,545 → R$ 1,55 (meio centavo para cima: nunca paga a menos).
2. IRRF (crédito): 0,005% × R$ 30.100,00 = R$ 1,505 → R$ 1,50 (para baixo: nunca abate a mais).
3. Dispensa: 0,005% × R$ 20.005,00 = R$ 1,00025 > R$ 1,00 → retido, crédito de R$ 1,00.
4. O resultado de cada grupo vai a centavos (bancário) antes de compensar o prejuízo, como no Demonstrativo.

## Esperado

- Fevereiro: imposto R$ 1,55 e IRRF R$ 1,50; março: IRRF R$ 1,00.
