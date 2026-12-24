# Conector: Excel "Negociação" da Área do Investidor B3

Cobre compras e vendas em bolsa de todas as corretoras brasileiras (XP, Rico, Nubank) num só arquivo (ADR 0002).

| Arquivo | Para que serve |
| --- | --- |
| `parser.py` | `parse_b3_negociacao(bytes) -> ParseResult`. Abre o .xlsx com openpyxl em modo somente leitura (XML lido via `defusedxml`), localiza as colunas pelo nome no cabeçalho e converte cada linha em `Trade` em BRL. |

## Como obter o arquivo

Área do Investidor (investidor.b3.com.br) → Extratos → **Negociação** → período desde a primeira compra → baixar em Excel.

## Colunas usadas

`Data do Negócio`, `Tipo de Movimentação` (Compra/Venda), `Mercado`, `Código de Negociação`, `Quantidade`, `Preço`. `Instituição` (opcional) vira a corretora do lançamento, com o nome curto quando conhecida ("XP INVESTIMENTOS CCTVM S/A" → "XP"). As demais (`Prazo/Vencimento`, `Valor`) são ignoradas. A busca é sem acento e sem maiúsculas.

## Defesas contra arquivo hostil

- Zip inspecionado antes de abrir: até 20 MB descomprimidos, razão de compressão até 100, até 200 membros.
- Lê no máximo 50 mil linhas (aviso no resultado) e 40 colunas.
- XML via `defusedxml` (DTD/entidades recusadas); qualquer falha de leitura descarta o arquivo inteiro com erro genérico.
- Ticker validado (letras, números, ponto, hífen; até 12 caracteres).

## Limitações conhecidas

- **Sem custos:** a B3 não informa corretagem/emolumentos. Para o preço médio, envie depois as notas de corretagem na mesma tela ([conector](../sinacor/README.md)) ou use o modelo CSV.
- **Mercado fracionário:** `ITSA4F` vira `ITSA4` (mesmo ativo do lote padrão).
- **Histórico parcial:** se o período exportado não incluir as compras, a primeira venda falha com "venda maior que a posição em carteira".
- **Day trade:** compra e venda do mesmo ativo no mesmo dia entram; o motor de posição separa a parte casada (ver `domain/portfolio`).
- Layout validado só com planilhas sintéticas; confirmar com uma exportação real anonimizada (pendência do ADR 0002).
