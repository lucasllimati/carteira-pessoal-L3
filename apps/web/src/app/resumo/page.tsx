import type { Metadata } from "next";

import { WeekView } from "./week-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Resumo da semana" };

export default function ResumoPage() {
  return <WeekView />;
}
