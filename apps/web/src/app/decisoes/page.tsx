import type { Metadata } from "next";

import { DecisionsView } from "./decisions-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Diário de decisões" };

export default function DecisionsPage() {
  return <DecisionsView />;
}
