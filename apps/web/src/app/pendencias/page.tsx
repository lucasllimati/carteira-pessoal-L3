import type { Metadata } from "next";

import { PendingView } from "./pending-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Pendências" };

export default function PendenciasPage() {
  return <PendingView />;
}
