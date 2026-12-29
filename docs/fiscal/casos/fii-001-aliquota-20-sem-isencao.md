# fii-001: Lucro com FII paga 20% em qualquer valor

- Fonte: [Lei 8.668/1993](https://www.planalto.gov.br/ccivil_03/leis/l8668.htm), arts. 18 e 20-D; [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 37
- Vigência aplicável: FII desde a Lei 9.779/1999; Fiagro desde a Lei 14.130/2021.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_fii_gain_pays_20_percent_without_exemption

## Entrada

| data       | operação | ativo        | valor       | resultado             |
| ---------- | -------- | ------------ | ----------- | --------------------- |
| 20/01/2026 | venda    | HGLG11 (FII) | R$ 5.000,00 | resultado R$ 1.000,00 |

## Cálculo

1. FII não entra no limite das ações: tributável.
2. Imposto: 20% × R$ 1.000,00 = R$ 200,00.
3. IRRF: 0,005% × R$ 5.000,00 = R$ 0,25 → soma do mês até R$ 1,00, dispensado.

## Esperado

- DARF R$ 200,00, vencimento 27/02/2026.
