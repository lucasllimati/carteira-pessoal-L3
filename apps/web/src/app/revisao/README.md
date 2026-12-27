# apps/web/src/app/revisao: Revisão do trimestre (`/revisao`)

Aba do Fechamento do mês. Junta o que outras telas já mostram; as contas ficam em `lib/quarter.ts`.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título; `instant = false` porque só aparece com sessão. |
| `quarter-view.tsx` | `QuarterView`: com o filtro de classe (T1), que vale para a rentabilidade e as metas; seis passos do último trimestre fechado (rentabilidade contra o CDI, dinheiro do dia a dia e proventos contra o trimestre anterior, metas das classes, objetivos e o que mudar), cada um com atalho e a marca "Conferi", guardada neste navegador por pessoa. |
| `quarter-view.test.tsx` | Testes Vitest do passo: título numerado e a marca ligada a ele. |
