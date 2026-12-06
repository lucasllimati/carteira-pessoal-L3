import type { Metadata } from "next";
import { Bricolage_Grotesque, IBM_Plex_Sans } from "next/font/google";

import { AppShell } from "@/components/app-shell";
import { ConfirmProvider } from "@/components/confirm-dialog";
import { PortfolioProvider } from "@/components/portfolio-provider";
import { THEME_BOOT_SCRIPT } from "@/lib/theme";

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
