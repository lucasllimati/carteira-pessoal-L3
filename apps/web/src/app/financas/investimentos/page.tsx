import type { Metadata } from "next";

import { InvestmentsAndBank } from "./investments-and-bank";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Investimentos e banco" };

export default function InvestimentosPage() {
  return <InvestmentsAndBank />;
}
