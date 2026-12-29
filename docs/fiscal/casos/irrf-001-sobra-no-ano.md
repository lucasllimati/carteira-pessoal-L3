# irrf-001: IRRF que sobra num mês abate os meses seguintes do ano

- Fonte: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, § 7º; [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 63, § 8º; Ajuda do programa IRPF 2026, Demonstrativo de Renda Variável, linha "IR fonte (Lei nº 11.033/2004)" a compensar (o corte de dezembro vem do programa; a lei não traz esse corte)
- Vigência aplicável: Desde 2005; compensação até dezembro do ano-calendário (Ajuda do programa).
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_withholding_left_in_a_month_offsets_later_months_of_the_same_year

## Entrada

| data       | operação | ativo        | valor        | resultado             |
| ---------- | -------- | ------------ | ------------ | --------------------- |
| 04/03/2026 | venda    | BOVA11 (ETF) | R$ 40.000,00 | resultado R$ 0,00     |
| 08/04/2026 | venda    | ação         | R$ 30.000,00 | resultado R$ 1.000,00 |

## Cálculo

1. Março: IRRF R$ 2,00, sem imposto → sobra R$ 2,00.
2. Abril: imposto R$ 150,00 − (R$ 1,50 + R$ 2,00) = R$ 146,50.

## Esperado

- Abril: DARF R$ 146,50.
