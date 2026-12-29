# apps/web/src/app/conferir-posicao: Conferir posição com a B3 (`/conferir-posicao`)

A quantidade de cada ativo no app contra a que a pessoa copiou da B3 ou da corretora. A conta é feita no navegador (`lib/position-check.ts`): o texto colado não é enviado nem guardado.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | A rota. |
| `position-check.tsx` | O campo de colar, as linhas não lidas e o que é diferente, com o que pode ser. |
| `position-check.test.tsx` | Os dois lados, tudo igual e valores ocultos. |
