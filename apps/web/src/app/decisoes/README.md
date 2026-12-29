# app/decisoes: diário de decisões (`/decisoes`)

Aba de Compras e vendas. O motivo de cada compra, venda ou de manter, o que faria vender, a espera antes de agir e a revisão de como se saiu ([ADR 0059](../../../../../docs/adr/0059-diario-de-decisoes.md)). As mesmas decisões aparecem na tela do ativo.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/decisoes`. |
| `decisions-view.tsx` | Os números do processo, o formulário, os ativos sem motivo e as listas: em espera, para rever e anotadas. |
| `decisions-view.test.tsx` | Testes de `decisions-view.tsx`. |
