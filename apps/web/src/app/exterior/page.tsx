import type { Metadata } from "next";

import { ExteriorView } from "./exterior-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Exterior e dólar" };

export default function ExteriorPage() {
  return <ExteriorView />;
}
