# carteira.adapters.connectors: leitores de arquivos e integrações

Transformam arquivos e respostas externas em lançamentos do ledger (`Trade`) e proventos (`IncomeEvent`). Não gravam nada: devolvem um `ParseResult`.

| Item | Para que serve |
| --- | --- |
| `base.py` | Tipos comuns: `ParseResult` (lançamentos, proventos, eventos, movimentos de renda fixa `FixedIncomeMovement`, linhas ignoradas por tipo, linhas de origem e erros; `clear()` descarta tudo), `ParseError` (linha 1 = cabeçalho, 0 = arquivo inteiro) e `RowError`. Funções de leitura tolerantes ao formato brasileiro: `parse_date` (DD/MM/AAAA ou AAAA-MM-DD), `parse_decimal` ("R$", milhar, vírgula decimal; float de célula convertido pela menor representação decimal), `parse_side` (compra/venda, C/V), `parse_ticker` (1 a 12 caracteres: letras, números, ponto ou hífen) e `normalize_label` (sem acentos/maiúsculas). Números com mais de 48 caracteres (antes de qualquer conta), mais de 20 dígitos significativos ou ordem de grandeza acima de 10^15 são recusados. `parse_decimal` com vírgula decimal só trata o ponto como milhar em grupos de três: "10.53" é 10,53, nunca 1053. `read_broker` (a corretora da linha: nome curto quando conhecida, fora quando parece número de conta) e `INSTITUTION_COLUMN`. |
| `template_csv` | Modelo CSV próprio, BR e exterior ([README](template_csv/README.md)). |
| `portfolio_sheet` | Planilha da carteira (compras e vendas, proventos) gerada pelo app, editada e enviada de volta ([README](portfolio_sheet/README.md)). |
| `ofx` | Extrato bancário OFX v1 e v2 para Finanças, sem parser XML ([README](ofx/README.md)). |
| `finance_table` | Extrato ou fatura em planilha CSV/XLSX com colunas mapeadas para Finanças ([README](finance_table/README.md)). |
| `pluggy` | Open Finance: contas, cartões e lançamentos pela Pluggy, só leitura ([README](pluggy/README.md)). |
| `xlsx.py` | Defesas comuns às planilhas da B3: `is_safe_zip` (membros, tamanho descomprimido e taxa de compressão), `READ_ERRORS` (falhas de leitura que viram erro genérico), limites e `first_row_labels` (cabeçalho normalizado, para saber qual relatório chegou). Contra planilha hostil: `scan_rows` limita as linhas **percorridas**, inclusive as vazias (60 mil; arquivo esparso com a linha 10^12 não prende a API), `reject_oversized` transforma célula acima de 256 caracteres em erro do arquivo inteiro e `sharedStrings.xml` tem teto de 5 MB. |
| `b3_negociacao` | Excel "Negociação" da Área do Investidor B3 ([README](b3_negociacao/README.md)). |
| `b3_movimentacao` | Excel "Movimentação" da Área do Investidor B3: negociações, eventos corporativos, proventos e renda fixa ([README](b3_movimentacao/README.md)). |
| `sinacor` | Notas SINACOR em PDF (Rico e XP), de corretagem e de empréstimo de ações (aluguel): texto em processo isolado e leitores ([README](sinacor/README.md)). |

## Regras

- Uma linha inválida vira `ParseError` com o número da linha e mensagem em pt-BR; as demais linhas continuam.
- Problema estrutural (arquivo vazio/corrompido, coluna obrigatória ausente) devolve só o erro, sem lançamentos.
- Arquivo hostil (corrompido, XML malformado, DTD, zip bomb, campos gigantes) vira erro genérico de arquivo, nunca exceção 500, e a mensagem nunca repete trechos do conteúdo.
- Nunca logar conteúdo do arquivo. Fixtures de teste sempre sintéticas.
- Próximos conectores (ADR 0002): extrato Nomad, CSV de corretora estrangeira (depende de arquivo anonimizado do dono, M3 em `docs/plans/2026-12-07-pendencias.md`). Use a skill `new-connector`.
