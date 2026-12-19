# carteira.adapters.connectors.sinacor: nota de corretagem

Lê a nota de negociação em PDF no padrão SINACOR (layout da Rico e da XP): tira o texto com o
desenho da página e interpreta. Quem grava é o caso de uso `application/brokerage_notes.py`
([ADR 0017](../../../../../../../docs/adr/0017-leitura-de-nota-em-pdf.md),
[plano](../../../../../../../docs/plans/2026-12-04-brokerage-notes.md)).

| Arquivo | Para que serve |
| --- | --- |
| `pdf.py` | `extract_text(bytes, senha)`: confere o `%PDF-` e chama o leitor num processo separado, sem as variáveis de ambiente do app, com 30 s de limite (`timeout` menor quando o prazo do envio está acabando) e o erro padrão descartado. Erros: não é PDF, falta senha ou senha errada (`PdfPasswordError.code`), recusado; passar do prazo é `PdfTimeoutError` (um tipo de recusado), para o envio saber se a culpa foi do prazo curto. |
| `pdf_worker.py` | O processo: abre com `pdfplumber` (até 30 páginas, folha até 3.000 pontos, 2 milhões de caracteres, 1 GiB de memória) e lê só o que está dentro da folha. Senha e arquivo entram pela entrada padrão; nada vai para disco nem log. |
| `win_memory.py` | Teto de memória no Windows (Job Object via `ctypes`); nos outros sistemas o `pdf_worker.py` usa `RLIMIT_AS`. |
| `parser.py` | `parse_notes(texto)` devolve `NotesResult` (notas e erros por folha). |
| `lending.py` | `parse_lending(texto)` lê a nota de empréstimo (aluguel): um contrato por bloco "Lado:". |

## Como usar

A pessoa baixa a nota no site da corretora e envia em **Importar → Nota de corretagem (PDF)**,
com a senha se o PDF pedir. A nota não cria negócios: ela acerta as taxas (e o dia do pregão)
dos que já estão na carteira, então o Excel da B3 do mesmo período vem antes. O PDF não é
guardado.

## O que é lido

| Da nota | Vai para |
| --- | --- |
| "Nr. nota Folha Data pregão" | número e data do pregão |
| Linhas `…-BOVESPA C/V VISTA ou FRACIONARIO` | negócio: título, código (só quando a nota traz, como nos FIIs), quantidade, preço e valor |
| "Líquido para dd/mm/aaaa" | data de liquidação |
| Taxas de liquidação, registro, termo/opções, A.N.A., emolumentos, transferência de ativos, operacional, execução, custódia, impostos e outros | custos a repartir (`C` abate); Perguntão 2026, pergunta 708 |
| "I.R.R.F. s/ operações" | imposto retido, fora dos custos; vale na apuração do IR quando o "Líquido para" mostra que saiu do dinheiro (ou quando a nota diz zero) e não passa de 0,005% das vendas; casos irrf-006 e irrf-007 |

## Onde grava

Cada negócio casado recebe sua parte dos custos em `trades.fees` (rateio pelo valor, caso
`custos-001`); o que veio na data de liquidação passa para o pregão. A nota e o valor anterior
de cada lançamento ficam em `brokerage_notes` e `brokerage_note_fees`, para desfazer.
Dedupe: SHA-256 do número, do pregão e dos negócios (sem o arquivo), por carteira; aplicar de
novo substitui.

## Regras e recusas

- Uma folha com "Líquido para" fecha a nota; sem ele, continua na seguinte (mesmo número).
- A folha é recusada, com o motivo, quando: não é nota; há mercado diferente de à vista e
  fracionário; quantidade × preço difere do valor; os negócios não somam o "Valor líquido das
  operações"; os custos não levam dele ao "Líquido para" (com ou sem o IRRF); ou a liquidação
  vem antes do pregão ou mais de 10 dias depois.
- Teto: 2 MB no envio, 30 páginas, 2 milhões de caracteres, 200 folhas, 2 mil negócios; no
  casamento, mil lançamentos iguais num dia. Mensagens não repetem o conteúdo.
- PDF que é foto (sem texto) é recusado: não há OCR.
- Notas de empréstimo (aluguel) têm leitor próprio (abaixo).

Testes: `tests/adapters/connectors/test_sinacor.py` (notas inventadas
`tests/fixtures/sinacor/nota-compra.txt` e `nota-venda.txt`), `test_sinacor_pdf.py` e
`tests/api/test_brokerage_notes_routes.py`.

## Nota de empréstimo (aluguel)

Mesma origem e mesmo leitor de PDF. De cada contrato saem: lado (doador ou tomador), papel,
abertura, vencimento, taxa, quantidades (original, liquidada e atual), valor do contrato, valor
de liquidação, remuneração, emolumento, I.R.R.F, corretagens, IR sobre a corretagem e valor
líquido, com o sinal impresso. A data de liquidação e o número vêm do cabeçalho da folha. O
número do contrato só entra em chaves (hash).

Recusa a folha inteira quando falta um campo. Quando o resumo financeiro difere da soma dos
contratos, grava e **avisa**: o layout foi conferido em notas anonimizadas (números sorteados),
então a regra do resumo ainda não foi validada com uma nota real. Gravar de novo a mesma nota
não repete. Testes: `tests/adapters/connectors/test_sinacor_lending.py` (nota inventada
`tests/fixtures/sinacor/nota-emprestimo.txt`) e `tests/api/test_lending_routes.py`.
