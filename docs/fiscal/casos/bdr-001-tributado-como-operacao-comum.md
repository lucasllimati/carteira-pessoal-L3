# bdr-001: BDR paga 15% sem a isenção das ações

- Fonte: [Solução de Consulta Cosit 39/2022](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=126441); [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 57
- Vigência aplicável: Entendimento publicado em 2022.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_bdr_gain_is_taxed_like_etf

## Entrada

| data       | operação | ativo        | valor       | resultado           |
| ---------- | -------- | ------------ | ----------- | ------------------- |
| 05/08/2026 | venda    | AAPL34 (BDR) | R$ 8.000,00 | resultado R$ 400,00 |

## Cálculo

1. BDR não é ação para a isenção: 15% × R$ 400,00 = R$ 60,00.

## Esperado

- IR devido R$ 60,00.
