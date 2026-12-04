# carteira.adapters.connectors.sinacor: nota de corretagem

Lê o **texto** da nota de negociação no padrão SINACOR (layout da Rico e da XP), com o desenho
da página. Ainda não abre o PDF nem grava nada: isso vem com a tela de importação
([plano](../../../../../../../docs/plans/2026-12-04-brokerage-notes.md)).

| Arquivo | Para que serve |
|---|---|
| `parser.py` | `parse_notes(texto)` devolve `NotesResult` (notas e erros por folha). |

## O que é lido

| Da nota | Vai para |
|---|---|
| "Nr. nota Folha Data pregão" | número e data do pregão |
| Linhas `…-BOVESPA C/V VISTA ou FRACIONARIO` | negócio: título, código (só quando a nota traz, como nos FIIs), quantidade, preço e valor |
| "Líquido para dd/mm/aaaa" | data de liquidação |
| Taxas de liquidação, registro, termo/opções, A.N.A., emolumentos, transferência de ativos, operacional, execução, custódia, impostos e outros | custos a repartir (`C` abate); Perguntão 2026, pergunta 708 |
| "I.R.R.F. s/ operações" | imposto retido, fora dos custos |

## Regras e recusas

- Uma folha com "Líquido para" fecha a nota; sem ele, continua na seguinte (mesmo número).
- A folha é recusada, com o motivo, quando: não é nota; há mercado diferente de à vista e
  fracionário; quantidade × preço difere do valor; os negócios não somam o "Valor líquido das
  operações"; ou os custos não levam dele ao "Líquido para" (com ou sem o IRRF).
- Teto: 2 milhões de caracteres, 200 folhas, 2 mil negócios. Mensagens não repetem o conteúdo.
- Notas de empréstimo (aluguel) ainda não são lidas.

Testes: `tests/adapters/connectors/test_sinacor.py`, com as notas inventadas
`tests/fixtures/sinacor/nota-compra.txt` e `nota-venda.txt`.
