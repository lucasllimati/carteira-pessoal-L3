# portfolio_sheet: planilha de compras e vendas da carteira

Vai e volta: o app gera, a pessoa edita no Excel e envia de novo ([ADR 0024](../../../../../../../docs/adr/0024-planilha-da-carteira-vai-e-volta.md)).

| Arquivo | Para que serve |
| --- | --- |
| `writer.py` | Gera `.xlsx` (datas e números de verdade) ou `.csv` (`;`, vírgula decimal, DD/MM/AAAA, BOM). |
| `parser.py` | `is_portfolio_sheet` reconhece o arquivo (CSV pela coluna `id`; Excel pelas colunas) e `parse_portfolio_sheet` devolve linhas com o número da linha, o `id` e o lançamento, mais os erros por linha. |

Colunas: `data`, `ticker`, `operacao` (compra/venda), `quantidade`, `preco`, `custos`, `moeda` (BRL/USD) e `id`.

- `id` vazio é lançamento novo; `id` alterado (que não é um identificador) é erro da linha.
- O Excel guarda 15 algarismos: número maior sai como texto, e a comparação ignora diferença além disso.
- Limites dos outros leitores de planilha: 2 MB, zip conferido, 60 mil linhas, células de até 256 caracteres. Perto de 20 mil lançamentos o CSV passa de 2 MB; o Excel ocupa menos.
- Não vão na planilha: proventos, eventos corporativos e renda fixa.
