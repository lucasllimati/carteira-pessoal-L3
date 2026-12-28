# apps/web/src/app/resumo: Resumo da semana (`/resumo`)

Aba do Fechamento do mês. Junta numa tela o que já existe em outras: não tem conta própria além da frase do topo (`lib/weekly.ts`).

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título; `instant = false` porque só aparece com sessão. |
| `week-view.tsx` | `WeekView`: filtros de moeda e de classe (T1), "Avisos dos fundos" quando há algum; a frase dos últimos 7 dias, **Ganho na semana** (o `ResultBreakdown` da Análise, pelo `GET /portfolio/contributions?since=`, só com as cotações ligadas), **Proventos na semana** (`WeekIncomeCard`), **Próximos 7 dias**, **Oportunidades**, quantos lançamentos pedem conferência (`GET /portfolio/issues`) e **Para fazer**; o aviso de DARF no topo. Uma moeda por vez; sem cotações, convida a ligar e fala só dos proventos. |
| `week-view.test.tsx` | Proventos da semana: total, quem pagou, semana sem provento e valores ocultos. |
| `week-money-card.tsx` | `WeekMoneyCard`: quanto entrou e saiu de Finanças em 7 dias, contra a média das quatro semanas anteriores (`weekMoney`, de `GET /finance/days`). |
| `week-money-card.test.tsx` | Comparação, semana sem lançamento e valores ocultos. |
