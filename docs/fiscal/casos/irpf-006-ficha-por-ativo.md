# irpf-006: Ficha por ativo (CNPJ, proventos do ano e histórico)

- Fonte: campos das fichas Bens e Direitos (grupo, código, localização, CNPJ, discriminação, situação em 31/12 dos dois anos, negociado em bolsa e código de negociação) e Rendimentos Isentos e Exclusivos (CNPJ e nome da fonte pagadora, valor) do programa IRPF 2026, já conferidos nos casos irpf-001 e irpf-003; custo de aquisição pela Lei 9.250/1995, art. 25, § 2º (caso irpf-002). CNPJ alfanumérico: IN RFB 2.229/2024. Pedido e aprovação do dono em 18/12/2026 (plano `docs/plans/2026-12-18-ficha-irpf-por-ativo.md`).
- Vigência aplicável: os mesmos anos dos casos irpf-001 e irpf-003 (os códigos ficam em branco nos anos sem tabela conferida). Nenhuma regra nova: a ficha só junta o que o relatório já calcula com o cadastro do ativo.
- Teste: `apps/api/tests/api/test_irpf_routes.py`::test_each_asset_carries_its_sheet_with_registry_income_and_history

## Entrada

Os mesmos lançamentos e proventos do caso irpf-003, mais o cadastro de ITSA4 com o CNPJ `11.222.333/0001-81` (sintético) e a razão social "Holding Exemplo S.A.". HGLG11 sem cadastro.

| data                    | ativo  | operação                          | quantidade | valor                        |
| ----------------------- | ------ | --------------------------------- | ---------- | ---------------------------- |
| 10/03/2024              | ITSA4  | compra                            | 1.000      | R$ 10,00 + R$ 5,00 de custos |
| 15/12/2024              | ITSA4  | dividendo                         |            | R$ 99,00                     |
| 12/05/2025              | ITSA4  | venda                             | 500        | R$ 12,00                     |
| 14/09/2025              | HGLG11 | compra                            | 10         | R$ 160,00                    |
| 15/07/2025 e 16/07/2025 | BBAS3  | compra e venda                    | 100        | R$ 25,00 e R$ 24,00          |
| 2025                    | ITSA4  | dividendos R$ 50,00 e JCP R$ 8,50 |            |                              |
| 2025                    | HGLG11 | rendimento R$ 11,00               |            |                              |

## Cálculo

1. A ficha vale para cada ativo de Bens e Direitos do ano (casos irpf-001 e irpf-004).
2. CNPJ e razão social vêm do cadastro do ativo. Sem eles, a ficha manda preencher em Cadastro.
3. Os proventos do ano por ativo são os mesmos do cartão Rendimentos, no código de cada um (caso irpf-003); os estimados ficam de fora (caso irpf-005).
4. O histórico tem uma linha por ano até o ano pedido, nos anos com posição em 31/12, provento registrado ou negócio (ou evento societário); ano parado sem nada fica de fora. Cada linha traz a quantidade e o custo em 31/12 (média ponderada, caso irpf-002) e os proventos registrados em reais no ano: de qualquer tipo, sem os estimados e sem a bonificação (que vai no código 18 da ficha do ano). Por isso o número do histórico pode diferir da soma dos códigos do ano.
5. A fonte pagadora mostrada é o CNPJ e a razão social do cadastro do ativo; a tela pede para conferir no informe de rendimentos (em alguns fundos quem paga tem outro CNPJ).

## Esperado (ano-calendário 2025)

- ITSA4: CNPJ `11222333000181`, "Holding Exemplo S.A.".
  - Proventos: Isentos 09 R$ 50,00 e Exclusivos 10 R$ 8,50.
  - Histórico: 2024 com 1.000 ações, R$ 10.005,00 e R$ 99,00; 2025 com 500 ações, R$ 5.002,50 e R$ 58,50.
- HGLG11: sem CNPJ.
  - Proventos: Isentos 99 R$ 11,00.
  - Histórico: 2025 com 10 cotas, R$ 1.600,00 e R$ 11,00.
- BBAS3: uma linha em 2025, zerada.
- Pedindo 2024: o histórico de ITSA4 para em 2024.
- Outros ramos testados: bonificação de BBDC4 aparece no código 18 da ficha (`test_bonus_only_asset_and_bonus_income_do_not_break_the_report`); ano parado fica fora (`test_a_year_without_position_income_or_trade_is_left_out_of_the_history`); estimado fora do ano e do histórico (`test_income_auto_routes.py`::test_estimates_stay_out_of_the_irpf_lines).
