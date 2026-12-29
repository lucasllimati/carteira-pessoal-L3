# irpf-002: Situação em 31/12 pelo custo de aquisição

- Fonte: [Lei 9.250/1995](https://www.planalto.gov.br/ccivil_03/leis/l9250.htm), art. 25, § 2º; [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), perguntas 719 e 720
- Vigência aplicável: Desde 1996.
- Teste: `apps/api/tests/domain/tax/test_irpf.py`::test_description_uses_quantity_and_average_cost

## Entrada

| data       | quantidade        | custo                    |
| ---------- | ----------------- | ------------------------ |
| 31/12/2025 | 1.500 ações ITSA4 | custo total R$ 15.225,75 |

## Cálculo

1. Custo médio: R$ 15.225,75 ÷ 1.500 = R$ 10,1505 (ponderado, com custos de compra; até 4 casas para a conta fechar).
2. Nunca o valor de mercado.

## Esperado

- Descrição: "1.500 ações ITSA4, custo médio de R$ 10,1505 (custo total de R$ 15.225,75), em 31/12/2025."
