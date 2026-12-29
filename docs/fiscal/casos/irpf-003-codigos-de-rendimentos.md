# irpf-003: Códigos dos rendimentos de bolsa na declaração

- Fonte: Ajuda do programa IRPF 2026 (fichas Rendimentos Isentos e Não Tributáveis e Rendimentos Sujeitos à Tributação Exclusiva); [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 320 (JCP)
- Vigência aplicável: declaração de 2026 (ano-calendário 2025); anos seguintes até a Receita publicar a tabela nova, com aviso; anos anteriores sem código.
- Teste: `apps/api/tests/api/test_irpf_routes.py`::test_income_codes_follow_the_2026_program

## Entrada

| rendimento                                      | classe do ativo | ano  | valor               |
| ----------------------------------------------- | --------------- | ---- | ------------------- |
| dividendo ITSA4                                 | Ações           | 2025 | R$ 30,00 + R$ 20,00 |
| rendimento HGLG11                               | FIIs            | 2025 | R$ 11,00            |
| lucro isento (maio/2025, vendas de R$ 6.000,00) | Ações           | 2025 | R$ 997,50           |
| JCP ITSA4                                       | Ações           | 2025 | R$ 8,50             |

## Cálculo

1. Cada provento vai para o código do seu tipo **e** da classe do ativo; dividendo de BDR e rendimento de outra classe ficam "fora destas linhas" com o motivo (dúvida 3).
2. O lucro isento é a soma dos meses isentos da apuração mensal; a bonificação, quantidade × custo atribuído.

## Esperado

- Isentos 09: ITSA4 R$ 50,00; 99: HGLG11 R$ 11,00 (com o aviso das condições de isenção); 20: R$ 997,50; 18: bonificações com custo. Exclusivos 10: ITSA4 R$ 8,50, pelo ano do crédito quando há a aprovação da B3 guardada (caso jcp-002); senão, pelo ano do pagamento.
