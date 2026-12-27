# adapters.connectors.pluggy: Open Finance (Finanças)

Só funciona com as chaves da própria pessoa ([ADR 0046](../../../../../../../docs/adr/0046-open-finance-pela-pluggy.md)).

| Arquivo | Para que serve |
| --- | --- |
| `client.py` | `PluggySource.open(BankKeys)` → `PluggySession` com `item`, `accounts` e `transactions(conta, desde)`. Host fixo, sem cookies, proxy, redirecionamento nem compressão; até 12 MB por página, 20 páginas e 45 s por leitura. Falha vira `BankSourceError` com `BankProblem` (`keys`, `not_found`, `unavailable`), sem o corpo da resposta. |
| `reader.py` | `read_accounts` (contas e cartões em BRL ou USD) e `read_statement` → `OfxStatement`, o mesmo formato do OFX, e quantas linhas não deu para ler. `needs_renewal` diz se a autorização venceu. |

## Regras da leitura

- **Sinal:** conta, saída negativa (o tipo manda); cartão, compra positiva na Pluggy, invertida aqui.
- **Data:** instante em UTC vira dia em São Paulo; meia-noite em ponto é data sem hora.
- **Pendente:** fora na conta; dentro no cartão (fatura aberta), menos a parcela que ainda vai cair.
- **Outra moeda:** vale o valor na moeda da conta; sem ele, a linha fica de fora e é contada.

A versão da rota de lançamentos é a `/v2/transactions` (a anterior sai do ar em 2026-12-31). Testes em `tests/adapters/connectors/test_pluggy.py`, com transporte simulado.

`read_investments` lê `/investments` (paginado): código da bolsa ou CNPJ do fundo, quantidade e saldo. Vendido por inteiro fica de fora.
