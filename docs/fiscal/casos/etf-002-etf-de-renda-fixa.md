# etf-002: ETF de renda fixa fica fora do DARF e usa o código 07.08

- Fonte: Ajuda do programa IRPF 2026, grupo 07 (06 = ETF de ações, Lei 14.754/2023; 08 = ETF de renda fixa, Lei 13.043/2014, art. 2º); Lei 14.754/2023, arts. 18, II e 22
- Vigência aplicável: Tabela do programa IRPF 2026. A regra de IR do ETF de renda fixa (Lei 13.043/2014) não foi conferida aqui (dúvida 14).
- Teste: `apps/api/tests/domain/tax/test_irpf.py`::test_fixed_income_etf_uses_its_own_code; `apps/api/tests/api/test_tax_routes.py`::test_sales_outside_the_monthly_rules_are_listed_with_the_reason

## Entrada

| data       | operação | ativo                      | valor       | resultado |
| ---------- | -------- | -------------------------- | ----------- | --------- |
| 10/03/2026 | compra   | IMAB11 (ETF de renda fixa) | R$ 1.000,00 |           |
| 12/05/2026 | venda    | IMAB11                     | R$ 1.100,00 | R$ 100,00 |

## Cálculo

1. IMAB11 está na lista de ETFs de renda fixa do app: a venda fica fora da apuração mensal, com o motivo.
2. Em Bens e Direitos, código 07.08, não 07.06.

## Esperado

- Nenhum DARF pelo IMAB11; código 07.08 na declaração. ETF de renda fixa fora da lista é tratado como ETF de ações, com aviso.
