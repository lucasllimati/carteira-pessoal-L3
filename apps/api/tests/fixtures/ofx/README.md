# fixtures/ofx: golden files do leitor OFX (sintéticos)

Dados **inventados** (conta, nomes e valores fictícios). Cada `.ofx` tem o resultado esperado ao lado (`.expected.json`), conferido por `tests/adapters/connectors/test_ofx.py`.

| Arquivo | Para que serve |
| --- | --- |
| `banco-v1.ofx` | OFX 1.x (SGML): cabeçalho em texto, tags de valor sem fechamento, Windows-1252, vírgula decimal, NAME + MEMO, uma linha sem data (erro de linha) e duas compras iguais em dias diferentes. |
| `banco-v1.expected.json` | O que o leitor deve devolver para `banco-v1.ofx`. |
| `banco-v2.ofx` | OFX 2.x (XML): tags fechadas, UTF-8, entidade `&amp;` e um lançamento sem FITID. |
| `banco-v2.expected.json` | O que o leitor deve devolver para `banco-v2.ofx`. |
