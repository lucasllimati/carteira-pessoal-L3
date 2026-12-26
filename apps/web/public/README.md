# apps/web/public: arquivos estáticos

Servidos pelo Next na raiz do site, sem passar por rota nem pela API. Nada aqui tem dado de pessoa.

| Item | Para que serve |
| --- | --- |
| `icons` | Ícones do app instalado (PWA), citados em `src/app/manifest.ts` ([README](icons/README.md)). |
| `sw.js` | Service worker só dos avisos no celular (ADR 0038): busca o texto na Carteira e abre a tela certa no toque. Sem `fetch` nem cache. Testado em `src/lib/phone-notices.test.ts`. |
