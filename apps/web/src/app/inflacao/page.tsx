import type { Metadata } from "next";

import { InflationView } from "./inflation-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Inflação" };

export default function InflationPage() {
  return <InflationView />;
}
