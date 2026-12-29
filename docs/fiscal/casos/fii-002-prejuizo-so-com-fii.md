# fii-002: Prejuízo de FII só abate lucro de FII

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 37, § 2º
- Vigência aplicável: Desde 2015.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_fii_loss_does_not_offset_stock_gains

## Entrada

| data       | operação | ativo | valor        | resultado              |
| ---------- | -------- | ----- | ------------ | ---------------------- |
| 10/06/2026 | venda    | ação  | R$ 30.000,00 | resultado R$ 3.000,00  |
| 11/06/2026 | venda    | FII   | R$ 10.000,00 | resultado −R$ 1.000,00 |

## Cálculo

1. Operações comuns: base R$ 3.000,00 → R$ 450,00.
2. FII: prejuízo de R$ 1.000,00 fica no grupo FII; não abate o ganho das ações.

## Esperado

- IR devido R$ 450,00 · prejuízo de FII a compensar R$ 1.000,00.
