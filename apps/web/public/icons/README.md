# apps/web/public/icons: ícones do app instalado

Desenho próprio, sem marca de terceiros: três barras crescentes (duas claras e a maior em amarelo-ipê) sobre o verde-mata da marca (`--brand` do tema Mata claro). Gerados com Pillow a partir da mesma geometria do `icon.svg`; ao mudar o desenho, refaça os quatro arquivos juntos (e o `src/app/apple-icon.png`). O teste `src/app/manifest.test.ts` confere que cada ícone do manifest existe com o tamanho declarado.

| Item | Para que serve |
| --- | --- |
| `icon-192.png` | Ícone 192×192 (`purpose: any`), cantos arredondados e fundo transparente fora deles. |
| `icon-512.png` | Ícone 512×512 (`purpose: any`), o mesmo desenho; usado na tela de abertura do Android. |
| `icon-maskable-512.png` | Ícone 512×512 `maskable`: fundo cheio e desenho dentro da zona segura (círculo central de 80%), para o sistema recortar no formato dele. |
| `icon.svg` | Versão vetorial (`sizes: any`) do mesmo desenho, para telas de alta densidade. |
