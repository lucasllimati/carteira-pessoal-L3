# portfolio_sheet: planilha da carteira (compras e vendas, proventos)

Vai e volta: o app gera, a pessoa edita no Excel e envia de novo ([ADR 0024](../../../../../../../docs/adr/0024-planilha-da-carteira-vai-e-volta.md)).

| Arquivo | Para que serve |
| --- | --- |
| `writer.py` | Gera `.xlsx` com as abas "Compras e vendas" e "Proventos" (datas e números de verdade) ou `.csv` só com as compras e vendas (`;`, vírgula decimal, DD/MM/AAAA, BOM). |
| `parser.py` | `is_portfolio_sheet` reconhece o arquivo (CSV pela coluna `id`; Excel pelas colunas) e `parse_portfolio_sheet` acha cada aba pelo cabeçalho e a devolve lida, ou `None` se ela não está no arquivo. |
| `tab.py` | Leitura de uma aba: `SheetRow` (linha, `id` e valor), `SheetTab` (linhas e erros), `Cells` (células pelo nome da coluna) e `read_tab`. Número em texto no Excel com um ponto só e três casas ("1.500") é recusado com a explicação, em vez de adivinhar. |
| `income.py` | Colunas da aba "Proventos" e `SheetIncome`, o provento como a pessoa o informa (por cota ou pelo total). |

Compras e vendas: `data`, `ticker`, `operacao` (compra/venda), `quantidade`, `preco`, `custos`, `moeda` (BRL/USD) e `id`.

Proventos: `pagamento`, `data_com`, `ticker`, `tipo` (dividendo, jcp, rendimento, outro), `valor_por_cota`, `quantidade`, `total`, `moeda` e `id`. Com `valor_por_cota` preenchido, a quantidade e o total são só para ler: o app os calcula pela posição na data com.

- `id` vazio é lançamento novo; `id` alterado (que não é um identificador) é erro da linha.
- O Excel guarda 15 algarismos: número maior sai como texto, e a comparação ignora diferença além disso.
- Limites dos outros leitores de planilha: 2 MB, zip conferido, 60 mil linhas, células de até 256 caracteres. Perto de 20 mil lançamentos o CSV passa de 2 MB; o Excel ocupa menos.
- Não vão na planilha: proventos estimados, eventos corporativos e renda fixa.
