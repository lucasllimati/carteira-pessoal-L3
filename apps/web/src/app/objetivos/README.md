# apps/web/src/app/objetivos: objetivos com nome e prazo

Rota `/objetivos`, aba da página Patrimônio (`/patrimonio`; o menu acende "Patrimônio"). Dados de `/objectives` e `/finance/accounts`.

| Arquivo | Papel |
| --- | --- |
| `page.tsx` | Rota e título. |
| `objectives-view.tsx` | Lista com progresso, quanto falta e quanto guardar por mês (ações em forma de link com 44 px de toque); "Guardei mais" soma ao guardado (sem conta ligada); criar, editar e apagar. A meta que segue um número do app diz quanto falta e a data no ritmo atual (`PaceText`). Abaixo, as metas de patrimônio e de renda passiva. |
| `pace-text.test.tsx` | Testes Vitest da frase do ritmo: acima do limite, prazo, sem ritmo e meta alcançada. |
| `objective-form.tsx` | Formulário: nome, valor, mês-alvo e conta acompanhada ou valor guardado informado. |
