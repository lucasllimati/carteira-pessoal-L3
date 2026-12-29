# apps/web/src/app/patrimonio: patrimônio líquido

Rota `/patrimonio` ("Estou ficando mais rico?"), com a aba Objetivos (`/objetivos`). Dados de `/portfolio` (carteira principal), `/reserve`, `/finance/summary`, `/income`, `/finance/loans` e `/net-worth/history`.

| Arquivo | Papel |
| --- | --- |
| `page.tsx` | Rota e título. |
| `net-worth-view.tsx` | Patrimônio líquido (`NetWorthCard`: investimentos da carteira principal + reserva + contas − faturas, taxa de poupança, quanto a reserva e os proventos cobrem e as metas de patrimônio e de renda passiva) a nota da saúde financeira (`HealthCard`) e o mês a mês (`NetWorthHistoryCard`, com a reserva em linha própria na ponte até o investido e o aviso de que o dólar fica fora). Sem investimentos, o convite curto (`InvestInvite`) no fim. Em outra carteira, só o aviso para trocar para a principal (ADR 0009). Esqueleto com `role="status"` enquanto carrega. O mês a mês do patrimônio é pedido uma vez aqui e vai para o histórico e para a meta ("no ritmo atual, chega em ..."). No topo, a frase-resumo do mês (`netWorthStory`). |
| `year-ago-card.tsx` | `YearAgoCard`: "Você há um ano", patrimônio, proventos por mês e taxa de poupança lado a lado (`lib/year-ago.ts`). Some sem dados nas duas pontas. |
| `liquidity-card.tsx` | "Quanto dá para usar, e quando" e o teste de aperto: por quanto tempo o dinheiro paga as contas. |
| `liquidity-card.test.tsx` | Testes de `liquidity-card.tsx`. |
| `year-ago-card.test.tsx` | Testes de marcação: valores, mudança em palavras e valores ocultos. |
| `fgts-card.tsx` | `FgtsCard`: saldo do FGTS informado à mão, fora do patrimônio líquido. |
| `fgts-card.test.tsx` | Testes de marcação: total, sem saldo e valores ocultos. |
