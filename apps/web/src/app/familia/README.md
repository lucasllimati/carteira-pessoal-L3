# apps/web/src/app/familia: Família (`/familia`)

Compartilhar uma carteira, só para ver, com outra conta do app (ADR 0018), e somar o seu patrimônio com o que compartilharam com você (ADR 0021).

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | A rota. |
| `family-view.tsx` | Compartilhadas com você (ver ou sair), quem vê as suas (com a última abertura e tirar o acesso, em dois cliques) e estados de carregando, vazio e erro. Cada lista só aparece com alguém nela; no primeiro uso, o formulário de compartilhar vem logo depois do texto, e uma linha no fim explica como ver a carteira de outra pessoa. Padrão visual (2026-12-11): botões pelas constantes de `components/ui.ts` (mesma altura lado a lado), títulos `font-display text-lg` e cartões sem borda. |
| `folha/` | Folha para a família (`/familia/folha`), para imprimir ([README](folha/README.md)). |
| `family-overview.tsx` | Investimentos da família (ADR 0021): só carrega ao clicar em Somar; total em reais (dólar pela PTAX, sem ela fica fora e avisa), por pessoa e por classe, com cotações só onde permitidas, carteiras fora da soma pelo teto diário e "ocultar valores". Padrão visual (2026-12-11): botões pelas constantes de `components/ui.ts` (mesma altura lado a lado), títulos `font-display text-lg` e cartões sem borda. |
| `share-form.tsx` | Dar acesso: carteira, e-mail da conta, permitir cotações (desligado por padrão), senha e, com 2FA, o código. Também permite, à parte e desligado por padrão, ver os totais de Finanças (ADR 0026). |
| `shared-portfolio.tsx` | A carteira de outra pessoa, só leitura: resumo por moeda, ativos por classe, ativos, renda fixa e outros, proventos por mês e os últimos recebidos. Cotações só se permitidas, com um botão próprio; respeita "ocultar valores". Padrão visual (2026-12-11): botões pelas constantes de `components/ui.ts` (mesma altura lado a lado), títulos `font-display text-lg` e cartões sem borda. Com a permissão, o botão **Ver Finanças** troca para `SharedFinanceView`. |
| `shared-finance.tsx` | `SharedFinanceView` (ADR 0026): totais de Finanças de outra pessoa no mês escolhido (até 12 meses atrás): em contas e cartões hoje, entrou, saiu, sobrou, e gastos e receitas por categoria. Só carrega ao pedir, porque cada abertura fica registrada. |
| `month-report.tsx` | `MonthReport` (ADR 0047): o relatório do mês da própria pessoa ou de quem compartilhou, com escolha do mês e impressão. Abre com o mês em frases e mostra a evolução do patrimônio e dos proventos. |
| `relatorio/` | A rota do relatório da própria pessoa ([README](relatorio/README.md)). |
