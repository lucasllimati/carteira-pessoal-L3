# app/renda-fixa/tesouro: taxas do Tesouro (`/renda-fixa/tesouro`)

As taxas do Tesouro Direto para quem compra hoje ([ADR 0063](../../../../../../docs/adr/0063-taxas-do-tesouro-e-premio.md)). Nada da pessoa sai: o servidor baixa o arquivo público inteiro.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/renda-fixa/tesouro`. |
| `treasury-view.tsx` | `TreasuryView`: carrega as taxas; sem cotações, convida a ligar. |
| `rates-card.tsx` | `RatesCard`: a taxa por tipo de título, quanto mudou e o gráfico de três anos do escolhido. |
| `rates-card.test.tsx` | Taxa, mudança, preço e a falta de resposta. |
