# apps/web/src/app/imposto/comprovantes: Comprovantes do ano (`/imposto/comprovantes`)

Os gastos do ano com saúde, educação e previdência (e os da etiqueta "irpf"), quais ainda não têm comprovante e o zip com tudo. Só junta: não diz o que é dedutível.

| Arquivo                    | Para que serve                                           |
| -------------------------- | -------------------------------------------------------- |
| `page.tsx`                 | A rota.                                                  |
| `receipts-folder.tsx`      | O ano, os grupos, o que falta e o botão de baixar.       |
| `receipts-folder.test.tsx` | O que falta, quando dá para baixar e os valores ocultos. |
