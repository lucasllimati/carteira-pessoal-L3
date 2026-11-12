---
name: ui-component
description: Padrão para criar telas e componentes do frontend (Next.js + shadcn/ui + Tailwind) da carteira e da central financeira, com tokens de design, estados de carregamento/vazio/erro, mobile-first, acessibilidade e modo ocultar valores. Use ao criar ou redesenhar qualquer tela, card, tabela ou gráfico.
---

# Componente de UI

1. Leia `.claude/rules/frontend.md`.
2. Escolha o padrão de tela em `references/padroes.md` (resumo/KPIs, tabela por classe, gráfico temporal, formulário de lançamento, importação).
3. Gráfico: carregue a skill `dataviz` antes. Direção visual nova: `frontend-design`.
4. Implemente com shadcn/ui; cores só por token semântico (`--gain`, `--loss`, `--neutral`, `--asset-<classe>`).
5. Checklist de entrega:
   - [ ] estados carregando / vazio (com ação) / erro (com retry)
   - [ ] funciona em 360 px e em desktop
   - [ ] valores via `formatMoney` e respeitam "ocultar valores"
   - [ ] ganho/perda com sinal + ícone, não só cor
   - [ ] foco visível, labels, contraste AA
6. Revise com `design:design-critique` e `design:accessibility-review` antes do PR em telas novas.
