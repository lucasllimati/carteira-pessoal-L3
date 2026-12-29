# daytrade-001: Day trade paga 20% sem a isenção, menos o IRRF de 1%

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 65, caput e §§ 11 e 15; [Perguntão 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), perguntas 706, 712 e 730; Lei 11.033/2004, art. 2º, I
- Vigência aplicável: desde 1º/1/2005 (regras do app)
- Teste: `apps/api/tests/domain/tax/test_tax_day_trade.py`::test_day_trade_pays_20_percent_with_no_exemption_minus_1_percent_withholding e ::test_ledger_day_trade_reaches_the_monthly_tax_and_fii_stays_outside

## Entrada

| data       | operação                            | ativo | valor              | resultado |
| ---------- | ----------------------------------- | ----- | ------------------ | --------- |
| 10/03/2026 | compra e venda de 1.000 (day trade) | ITSA4 | venda R$ 10.500,00 | R$ 500,00 |

## Cálculo

1. Vendas de ações no mês abaixo de R$ 20 mil, mas a isenção não vale para day trade (§ 15).
2. Imposto: 20% × R$ 500,00 = R$ 100,00.
3. IRRF estimado: 1% × R$ 500,00 = R$ 5,00 (sem o 0,005% sobre a venda de day trade).

## Esperado

- DARF R$ 95,00, código 6015.
