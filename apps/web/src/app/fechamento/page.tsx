import type { Metadata } from "next";

import { MonthCloseView } from "./month-close-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Fechamento do mês" };

export default function FechamentoPage() {
  return <MonthCloseView />;
}
