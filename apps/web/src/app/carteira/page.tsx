import type { Metadata } from "next";

import { PortfolioPreview } from "./portfolio-preview";

export const metadata: Metadata = {
  title: "Minha carteira · Carteira Pessoal",
};

export default function CarteiraPage() {
  return (
    <main className="mx-auto w-full max-w-5xl px-4 py-8 sm:py-12">
      <PortfolioPreview />
    </main>
  );
}
