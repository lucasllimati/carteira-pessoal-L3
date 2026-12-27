import type { Metadata } from "next";

import { TrashView } from "./trash-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Lixeira" };

export default function LixeiraPage() {
  return <TrashView />;
}
