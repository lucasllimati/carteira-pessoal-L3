# carteira.application.finance: casos de uso de Finanças (ADR 0014)

Sempre da pessoa da sessão; recurso de outra pessoa = `FinanceNotFoundError` (404).

| Arquivo | Para que serve |
|---|---|
| `context.py` | `Finance` (repositório, usuários, auditoria, chave mestra e a pessoa): `seal`/`open` cifram e decifram com a chave de dados da pessoa (contexto por coluna e pessoa) e `mac` dá o HMAC da pessoa (chave de deduplicação, número da conta). Erros `FinanceNotFoundError` (404) e `FinanceConflictError` (409). |
| `accounts.py` | Contas (`list_accounts` com saldo = inicial + lançamentos desde a data dele, `create_account`, `update_account`, `delete_account` com a palavra APAGAR quando há lançamentos; número da conta vira HMAC e 4 últimos cifrados) e categorias (`ensure_categories` com as padrão no primeiro acesso, `create_category`, `rename_category`, `delete_category` levando lançamentos e regras para a de sobra). Tetos: 30 contas, 100 categorias. |
| `categorize.py` | Regras aplicadas: `rules` (decifradas, com a direção pelo tipo da categoria: gasto só saídas, receita só entradas), `recompute` (só nos lançamentos dados, escolha manual e transferência ficam, gravação em lote por categoria), `reapply_rules` (todos, depois de uma regra nova) e `unlink_group` (desfaz a transferência e devolve os dois lados às regras). Separado para contas e importações usarem sem ciclo de import. |
| `transactions.py` | Lançamentos (`list_transactions` com filtros e busca na descrição decifrada, `create_transaction` com a categoria escolhida ou a das regras, `update_transaction` só para os à mão, `delete_transaction`), `categorize` (escolha manual e "aplicar a parecidos" criando a regra), `reapply_rules`, `list_rules`/`delete_rule` e transferências (`transfer_suggestions`, `link_transfer`, `unlink_transfer`). Tetos: 50 mil lançamentos, 500 regras. |
| `imports.py` | OFX: `preview` (linhas, duplicadas, categoria pelas regras, conta e moeda que não batem, saldo do banco) e `import_statement` (mesmo arquivo = já importado; chave HMAC do FITID ou de data, valor, descrição e ordem; extrato de outra conta ou moeda = 409; guarda o número da conta no primeiro OFX e o saldo do banco), `list_imports` e `undo_import` (desfaz as transferências ligadas). |
| `summary.py` | `month_summary`: contas com saldo e o total do mês por categoria, tipo e moeda (gasto = saída líquida, estorno abate; transferência fora; sem categoria à parte) e quantas transferências sugeridas há. |
| `export.py` | `export_finance`: Finanças decifrada para a exportação LGPD v15 (sem chaves internas nem HMAC). |
