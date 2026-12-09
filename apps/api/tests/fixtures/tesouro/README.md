# fixtures/tesouro: preços do Tesouro Direto (sintéticos)

Dados **inventados** no formato do `PrecoTaxaTesouroDireto.csv` do Tesouro Transparente (`;`, vírgula decimal, datas dd/mm/aaaa). Conferidos por `tests/adapters/market_data/test_tesouro_transparente.py`.

| Arquivo | Para que serve |
| --- | --- |
| `precos-sintetico.csv` | Dois dias do mesmo título (vale o mais recente), taxa de compra vazia, PU de resgate zerado (pulado), tipo desconhecido (pulado) e um título já vencido. |
| `precos-sintetico.expected.json` | Resultado esperado: o dia mais recente de cada título, com PU e taxa de resgate. |
