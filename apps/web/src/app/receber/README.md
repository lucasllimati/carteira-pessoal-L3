# apps/web/src/app/receber: arquivo compartilhado (`/receber`)

No Android, com o app instalado, a Carteira aparece no "Compartilhar" dos outros apps (`share_target` no `manifest.ts`). O service worker (`public/sw.js`) guarda o arquivo só na memória e abre esta tela, onde a pessoa escolhe o destino. Nada é gravado antes de ela conferir na tela de importar.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | A rota `/receber`. |
| `receive-view.tsx` | `ReceiveView`: mostra o arquivo e o manda para Importar investimentos ou para Finanças; sem arquivo, liga o recebimento e pede para compartilhar de novo. |
| `arquivo/route.ts` | Destino do envio quando o service worker ainda não está ligado: descarta sem ler e abre `/receber`. |
