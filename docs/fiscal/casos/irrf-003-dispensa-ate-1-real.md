# irrf-003: Retenção até R$ 1,00 é dispensada

- Fonte: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, § 4º; [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 63, § 4º
- Vigência aplicável: Desde 2005.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_withholding_of_one_real_or_less_is_waived

## Entrada

| data       | operação | ativo | valor        | resultado          |
| ---------- | -------- | ----- | ------------ | ------------------ |
| 03/02/2026 | venda    | ação  | R$ 20.000,00 | resultado R$ 10,00 |

## Cálculo

1. 0,005% × R$ 20.000,00 = R$ 1,00 → igual ao limite, dispensado.

## Esperado

- IRRF R$ 0,00.
