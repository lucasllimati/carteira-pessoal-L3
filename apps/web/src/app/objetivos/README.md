# apps/web/src/app/objetivos: objetivos com nome e prazo

Rota `/objetivos`. Dados de `/objectives` e `/finance/accounts`.

| Arquivo               | Papel                                                                                                                                   |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`            | Rota e título.                                                                                                                          |
| `objectives-view.tsx` | Lista com progresso, quanto falta e quanto guardar por mês; "Guardei mais" soma ao guardado (sem conta ligada); criar, editar e apagar. |
| `objective-form.tsx`  | Formulário: nome, valor, mês-alvo e conta acompanhada ou valor guardado informado.                                                      |
