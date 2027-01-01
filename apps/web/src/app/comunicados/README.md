# app/comunicados: comunicados das empresas e dos fundos (`/comunicados`)

Aba de Posições. Fatos relevantes, resultados, relatórios gerenciais, assembleias e ofertas dos ativos da pessoa e dos acompanhados, como lista de conferência: para ver, ver depois, já vi e dispensados ([ADR 0060](../../../../../docs/adr/0060-comunicados-da-cvm.md)).

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/comunicados`. |
| `notices-view.tsx` | `NoticesView` (carrega e marca) e `NoticeBoard`: próximas assembleias, filtros por situação, ativo, período e tipo, a lista e "Marcar os N desta lista como vistos". |
| `notice-row.tsx` | `NoticeRow`: um comunicado com o link oficial e as ações. |
| `notices-view.test.tsx` | Link em outra aba, ações, assembleia em destaque e CVM fora do ar. |
