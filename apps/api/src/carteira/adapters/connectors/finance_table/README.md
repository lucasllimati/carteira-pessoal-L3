# adapters.connectors.finance_table: planilha de extrato ou fatura (Finanças F2)

| Arquivo | Para que serve |
|---|---|
| `parser.py` | `read_table` (CSV em UTF-8 ou Windows-1252, separado por `;`, `,` ou tabulação, até 10 mil linhas e 40 colunas; XLSX com as defesas de `xlsx.py`: zip inspecionado, XML seguro, linhas percorridas e células limitadas; cabeçalho repetido ou vazio = arquivo inválido), `TableMapping` (colunas de data, descrição, valor ou débito e crédito, identificador opcional, formato da data e se o gasto vem positivo), `apply_mapping` (linhas no formato do OFX, `OfxTransaction`, e erros por linha) e `guess_mapping` (modelos prontos pelo cabeçalho: Nubank conta e cartão). Golden files sintéticos em `tests/fixtures/finance_table/`. |
