import type { Metadata } from "next";

import { QuarterView } from "./quarter-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Revisão do trimestre" };

export default function RevisaoPage() {
  return <QuarterView />;
}
