import type { Metadata } from "next";

import { FreshnessView } from "./freshness-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Tudo em dia?" };

export default function EmDiaPage() {
  return <FreshnessView />;
}
