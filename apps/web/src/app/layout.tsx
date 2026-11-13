import type { Metadata } from "next";
import { IBM_Plex_Sans } from "next/font/google";

import { AppShell } from "@/components/app-shell";
import { PortfolioProvider } from "@/components/portfolio-provider";

import "./globals.css";

const plex = IBM_Plex_Sans({
  variable: "--font-plex",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

export const metadata: Metadata = {
  title: { default: "Carteira Pessoal", template: "%s · Carteira Pessoal" },
  description: "Investimentos, proventos, imposto de renda e finanças num só lugar",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="pt-BR" className={`${plex.variable} h-full antialiased`}>
      <body className="min-h-full font-sans">
        <PortfolioProvider>
          <AppShell>{children}</AppShell>
        </PortfolioProvider>
      </body>
    </html>
  );
}
