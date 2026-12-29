# irrf-004: A dispensa de R$ 1,00 olha a soma do mês

- Fonte: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, § 5º; [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 63, § 5º
- Vigência aplicável: Desde 2005.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_the_one_real_waiver_looks_at_the_whole_month

## Entrada

| data       | operação | ativo | valor        | resultado |
| ---------- | -------- | ----- | ------------ | --------- |
| 03/02/2026 | venda    | ação  | R$ 12.000,00 |           |
| 04/02/2026 | venda    | ação  | R$ 12.000,00 |           |

## Cálculo

1. Cada dia daria R$ 0,60 (abaixo do limite), mas a lei soma o imposto do mês: R$ 1,20 > R$ 1,00.
2. Supõe uma corretora só (com várias, cada uma retém sobre as suas operações).

## Esperado

- IRRF R$ 1,20.
