import type { MetadataRoute } from "next";

import { APP_BACKGROUND } from "@/lib/theme";

// Web app manifest (convenção do Next: vira /manifest.webmanifest com o <link> no <head>).
// O service worker mostra avisos e recebe o arquivo compartilhado: o app instalado não guarda
// nada offline (threat-model.md).
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Carteira Pessoal",
    short_name: "Carteira",
    description: "Investimentos, proventos, imposto de renda e finanças num só lugar",
    id: "/",
    start_url: "/",
    scope: "/",
    display: "standalone",
    lang: "pt-BR",
    dir: "ltr",
    categories: ["finance"],
    // Toque longo no ícone (Android e Windows): o que mais se faz com pressa.
    shortcuts: [
      { name: "Anotar um gasto", short_name: "Gastos", url: "/financas" },
      { name: "Lançar compra ou venda", short_name: "Compra", url: "/lancamentos?novo=1" },
      { name: "Agenda", url: "/agenda" },
    ],
    // "Compartilhar" de outro app (Android): o service worker guarda o arquivo e abre /receber.
    share_target: {
      action: "/receber/arquivo",
      method: "POST",
      enctype: "multipart/form-data",
      params: {
        files: [
          {
            name: "arquivo",
            accept: [
              ".ofx",
              ".csv",
              ".xlsx",
              "application/x-ofx",
              "text/csv",
              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
              "application/octet-stream",
            ],
          },
        ],
      },
    },
    // Fundo do Mata claro: a barra do app instalado e a tela de abertura combinam com o
    // topo da página. O manifest é estático, então o tema escolhido não chega aqui.
    theme_color: APP_BACKGROUND.light,
    background_color: APP_BACKGROUND.light,
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" },
      {
        src: "/icons/icon-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
