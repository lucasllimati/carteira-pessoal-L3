# irpf-003: Códigos dos rendimentos de bolsa na declaração

- Fonte: Ajuda do programa IRPF 2026 (fichas Rendimentos Isentos e Não Tributáveis e Rendimentos Sujeitos à Tributação Exclusiva); [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 320 (JCP)
- Vigência aplicável: declaração de 2026 (ano-calendário 2025); anos seguintes até a Receita publicar a tabela nova, com aviso; anos anteriores sem código.
- Teste: `apps/api/tests/api/test_irpf_routes.py`::test_income_codes_follow_the_2026_program

## Entrada

| rendimento | classe do ativo |
|---|---|
| dividendo | Ações |
| rendimento | FIIs |
| lucro em mês com vendas de ações até R$ 20 mil | Ações |
| bonificação com custo informado | Ações |
| JCP | Ações |

## Cálculo

1. Cada provento vai para o código do seu tipo **e** da classe do ativo; dividendo de BDR e rendimento de outra classe ficam "fora destas linhas" com o motivo (dúvida 3).
2. O lucro isento é a soma dos meses isentos da apuração mensal; a bonificação, quantidade × custo atribuído.

## Esperado

- Isentos 09 (dividendos), 99 (FII e Fiagro, com o aviso das condições de isenção), 20 (lucro isento de ações) e 18 (bonificações); Exclusivos 10 (JCP).
