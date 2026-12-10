import type { Metadata, Viewport } from "next";
import { Bricolage_Grotesque, IBM_Plex_Sans } from "next/font/google";

import { AppShell } from "@/components/app-shell";
import { ConfirmProvider } from "@/components/confirm-dialog";
import { PortfolioProvider } from "@/components/portfolio-provider";
import { APP_BACKGROUND, THEME_BOOT_SCRIPT } from "@/lib/theme";

import "./globals.css";

const plex = IBM_Plex_Sans({
  variable: "--font-plex",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

// Títulos e o número do patrimônio; o texto e as tabelas seguem em Plex (algarismos tabulares).
const bricolage = Bricolage_Grotesque({
  variable: "--font-bricolage",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: { default: "Carteira Pessoal", template: "%s · Carteira Pessoal" },
  description: "Investimentos, proventos, imposto de renda e finanças num só lugar",
  // Instalado na tela inicial do iPhone: abre sem a barra do Safari, com o nome curto.
  // O ícone vem de `apple-icon.png` e o manifest de `manifest.ts` (convenções do Next).
  appleWebApp: { capable: true, title: "Carteira", statusBarStyle: "default" },
};

// Cor da barra do navegador e do app instalado: o fundo do tema automático (claro/escuro).
export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: APP_BACKGROUND.light },
    { media: "(prefers-color-scheme: dark)", color: APP_BACKGROUND.dark },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // O script do <head> põe o tema escolhido antes da pintura (sem piscar); por isso o
    // <html> do servidor e o do navegador podem diferir em `data-theme`.
    <html
      lang="pt-BR"
      className={`${plex.variable} ${bricolage.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }} />
      </head>
      <body className="min-h-full font-sans">
        <PortfolioProvider>
          <ConfirmProvider>
            <AppShell>{children}</AppShell>
          </ConfirmProvider>
        </PortfolioProvider>
      </body>
    </html>
  );
}
