# fixtures/finance_table: planilhas de extrato e fatura (sintéticas)

Dados **inventados**. Cada `.csv` tem o resultado esperado ao lado (`.expected.json`: o mapeamento usado, `auto` = modelo pronto pelo cabeçalho, as linhas e os números das linhas com erro), conferido por `tests/adapters/connectors/test_finance_table.py`.

| Arquivo | Para que serve |
| --- | --- |
| `nubank-cartao.csv` | Formato da fatura do cartão Nubank (`date,title,amount`): compra positiva, estorno negativo, parcela na descrição e uma linha com valor ruim. |
| `nubank-cartao.expected.json` | Resultado esperado. |
| `nubank-conta.csv` | Formato do extrato da conta Nubank (`Data,Valor,Identificador,Descrição`), UTF-8 com BOM e identificador único por linha. |
| `nubank-conta.expected.json` | Resultado esperado. |
| `banco-colunas.csv` | Planilha genérica com `;`, Windows-1252, débito e crédito em colunas separadas e vírgula decimal (mapeamento escolhido à mão). |
| `banco-colunas.expected.json` | Resultado esperado. |
