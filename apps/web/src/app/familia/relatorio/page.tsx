import type { Metadata } from "next";

import { MonthReport } from "../month-report";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Relatório do mês" };

export default function RelatorioPage() {
  return <MonthReport shareId={null} />;
}
