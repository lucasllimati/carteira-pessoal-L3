import type { Metadata } from "next";

import { AnnualReportView } from "./annual-report-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Relatório anual" };

export default function RelatorioAnualPage() {
  return <AnnualReportView />;
}
