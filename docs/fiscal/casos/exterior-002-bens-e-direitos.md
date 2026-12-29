# exterior-002: Bens e Direitos do exterior em dólar e em reais

- Fonte:
  - [Lei 9.250/1995](https://www.planalto.gov.br/ccivil_03/leis/l9250.htm), art. 25: os bens são declarados pelo valor de aquisição, nunca pelo de mercado;
  - [Lei 14.754/2023](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/Lei/L14754.htm), art. 15: cotação de venda do BCB na data do fato gerador.
- Decisão do dono (2026-12-18, dúvida 10): ações, ETFs e REITs do exterior ficam no **grupo 03, código 01**, com o país (Estados Unidos, porque só entram operações em dólar). O custo em reais soma cada compra pela PTAX de venda do dia dela, a mesma conversão da apuração (caso exterior-001). ETF e REIT levam o aviso de conferir o código com um contador.
- Vigência: a tabela de códigos segue a regra versionada de `domain/tax/irpf.py`. Ano anterior à tabela conferida: código em branco. Ano seguinte: o da última tabela conferida, com o aviso de que a do ano ainda não foi conferida (`codes_confirmed: false`).
- Testes:
  - `apps/api/tests/domain/tax/test_tax_foreign.py` (`foreign_holdings`);
  - `apps/api/tests/domain/tax/test_irpf.py::test_foreign_description_has_dollars_reais_and_the_country`;
  - `apps/api/tests/api/test_tax_foreign_routes.py::test_the_holding_for_bens_e_direitos_in_dollars_and_reais` e `::test_a_year_without_the_checked_table_says_so`.

## Entrada (sintética)

A mesma do caso exterior-001:

| data       | operação | ativo        | valor        | PTAX venda |
| ---------- | -------- | ------------ | ------------ | ---------- |
| 20/03/2025 | compra   | VOO, 2 cotas | US$ 1.000,00 | 5,00       |
| 21/05/2025 | venda    | VOO, 1 cota  | US$ 600,00   | 6,00       |

## Cálculo

1. **Custo em dólar em 31/12/2025:** sobra 1 cota, ao custo médio de US$ 500,00.
2. **Custo em reais:** a compra convertida no dia dela, US$ 1.000,00 × 5,00 = R$ 5.000,00, e a venda baixa metade pelo custo médio em reais: R$ 2.500,00. A PTAX de hoje não entra.
3. **31/12/2024:** nenhuma cota, R$ 0,00.

## Várias compras a PTAX diferentes (teste de domínio)

| data     | operação                                       | valor        | PTAX venda | em reais          |
| -------- | ---------------------------------------------- | ------------ | ---------- | ----------------- |
| compra 1 | 10 ações a US$ 100,00 + US$ 1,00 de corretagem | US$ 1.001,00 | 5,00       | R$ 5.005,00       |
| compra 2 | 2 ações a US$ 110,00                           | US$ 220,00   | 5,50       | R$ 1.210,00       |
| venda    | 6 ações (metade)                               |              | 6,00       | baixa R$ 3.107,50 |

Antes da venda: 12 ações, US$ 1.221,00 e R$ 6.215,00 (cada compra no dia dela). A venda baixa metade pelo custo médio: sobram **6 ações, US$ 610,50 e R$ 3.107,50**. A PTAX da venda não muda o custo que fica.

## Esperado

- Grupo 03, código 01, país Estados Unidos.
- Situação em 31/12/2024: R$ 0,00. Situação em 31/12/2025: **R$ 2.500,00** (US$ 500,00 ao lado, para conferir).
- Discriminação: "1 cota VOO, negociada nos Estados Unidos, custo total de US$ 500,00 (R$ 2.500,00, cada compra convertida pela PTAX de venda do dia), em 31/12/2025."
- Ativo vendido no ano aparece com 0 em 31/12 e "posição vendida". Comprado e vendido dentro do ano não aparece: o resultado está nas vendas (caso exterior-001).
- Compra anterior a 2024 forma o custo pela PTAX do dia dela e aparece na situação de 31/12/2023.
- Confira com um contador; regras podem mudar.
