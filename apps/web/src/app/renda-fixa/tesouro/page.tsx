import type { Metadata } from "next";

import { TreasuryView } from "./treasury-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Taxas do Tesouro" };

export default function TreasuryPage() {
  return <TreasuryView />;
}
