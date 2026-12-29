# irpf-004: Bem comprado e vendido no mesmo ano também se declara

- Fonte: [Lei 9.250/1995](https://www.planalto.gov.br/ccivil_03/leis/l9250.htm), art. 25, caput; Ajuda do programa IRPF 2026, "Bens e Direitos Adquiridos e Alienados"; [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 007
- Vigência aplicável: Desde 1996.
- Teste: `apps/api/tests/domain/tax/test_irpf.py`::test_bought_and_sold_in_the_same_year_is_declared_with_dates_and_values

## Entrada

| data       | operação | ativo | quantidade | valor       |
| ---------- | -------- | ----- | ---------- | ----------- |
| 15/07/2025 | compra   | BBAS3 | 100        | R$ 2.500,00 |
| 16/07/2025 | venda    | BBAS3 | 100        | R$ 2.400,00 |

## Cálculo

1. Posição zero em 31/12/2024 e em 31/12/2025, mas o bem foi adquirido e alienado no ano: entra em Bens e Direitos.
2. Situações em branco (0,00); a discriminação traz quantidades, valores de aquisição (com custos) e de alienação e as datas.

## Esperado

- "Adquiridas e alienadas em 2025: 100 ações BBAS3 compradas por R$ 2.500,00 e vendidas por R$ 2.400,00, de 15/07/2025 a 16/07/2025."
