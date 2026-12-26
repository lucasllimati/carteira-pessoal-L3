# apps/web/src/app/familia/folha: Folha para a família (`/familia/folha`)

Onde está cada conta e investimento, para imprimir e guardar. Não tem senha nenhuma; os valores só entram se a pessoa marcar. Nada novo é gravado. As contas ficam em `lib/family-sheet.ts`.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | A rota. |
| `family-sheet.tsx` | `FamilySheet`: contas e cartões por instituição, ativos por corretora, renda fixa, dívidas em aberto e linhas para completar à mão. Vale para a carteira em uso. |
