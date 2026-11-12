# carteira.domain: regras de negócio puras

Coração do sistema. Código **sem I/O**: não acessa banco, rede, arquivo nem relógio do sistema; recebe dados e devolve resultados. Por isso é 100% testável com testes unitários e de propriedade.

Ainda sem módulos. Planejados (Fase 1):

| Módulo | Conteúdo |
|---|---|
| `money` | `Money(amount, currency)`, `Currency`, aritmética segura com `Decimal` |
| `assets` | `AssetClass`, `Asset` (ticker, classe, moeda) |
| `ledger` | Lançamentos canônicos (compra, venda, eventos corporativos) |
| `portfolio` | Cálculo de posição e preço médio a partir do ledger |
| `errors` | Hierarquia `DomainError` |

Regras: `.claude/rules/python.md` e `.claude/rules/money-and-dates.md`.
