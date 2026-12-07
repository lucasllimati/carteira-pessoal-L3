# adapters.connectors.ofx: extrato bancário OFX (Finanças)

| Arquivo | Para que serve |
| --- | --- |
| `parser.py` | `parse_ofx(bytes)` → `OfxStatement` (número da conta, moeda, saldo do banco e data, lançamentos `OfxTransaction` com FITID, data, valor com sinal, descrição e tipo, e erros de linha). Lê v1 (SGML) e v2 (XML) **sem parser XML** (tags por expressão regular: nada de entidade externa ou DTD), UTF-8 ou Windows-1252, ponto ou vírgula decimal, datas entre 1970 e 2100, descrição `NAME` + `MEMO` sem invisíveis até 200 caracteres. Não OFX ou mais de `MAX_TRANSACTIONS` (10 mil) = `OfxFileError`. O número da conta só serve para reconhecer a conta por HMAC (nunca em log nem em claro no banco). Golden files sintéticos em `tests/fixtures/ofx/`. F2: `kind` = `bank` (STMTRS) ou `card` (CCSTMTRS, fatura de cartão); mais de um extrato no arquivo é recusado; `parse_money` é usado também pelas planilhas. |
