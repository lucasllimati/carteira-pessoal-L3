# apps/web/public: arquivos estáticos

Servidos pelo Next na raiz do site, sem passar por rota nem pela API. Nada aqui tem dado de pessoa.

| Item | Para que serve |
| --- | --- |
| `icons` | Ícones do app instalado (PWA), citados em `src/app/manifest.ts` ([README](icons/README.md)). |
| `sw.js` | Service worker dos avisos no celular (ADR 0038), que busca o texto na Carteira e abre a tela certa no toque, e do arquivo compartilhado por outro app, que ele guarda só na memória até `/receber` pedir. Só trata o `POST /receber/arquivo`; sem cache. Testado em `src/lib/phone-notices.test.ts` e `src/lib/shared-file.test.ts`. |
