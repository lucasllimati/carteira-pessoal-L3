# /pendencias: Pendências

Tudo o que espera uma resposta da pessoa, com o botão para resolver ao lado (ADR 0049). "Tudo em dia?" é a outra aba.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título |
| `load.ts` | `loadPending` e `buildPending`: as leituras e os grupos, os mesmos da tela e do número do menu |
| `pending-view.tsx` | `PendingView` junta avisos dos ativos, eventos da B3, vencidos da Agenda, Finanças (a resolver, contas do mês, gastos que se repetem), fontes paradas, lembretes e arquivos novos da pasta; o que falhar é dito no fim. `PendingList` mostra |

As regras de agrupar e contar estão em `lib/pending.ts`. Esta tela não guarda nem calcula nada próprio.
