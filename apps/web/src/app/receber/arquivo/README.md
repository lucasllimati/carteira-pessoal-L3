# apps/web/src/app/receber/arquivo: envio do "Compartilhar" (`POST /receber/arquivo`)

| Arquivo | Para que serve |
| --- | --- |
| `route.ts` | Só responde quando o service worker (`public/sw.js`), que trata este caminho no navegador, ainda não está ligado: descarta o envio sem ler e abre `/receber`. |
