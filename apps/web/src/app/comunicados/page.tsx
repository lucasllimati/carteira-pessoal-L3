import type { Metadata } from "next";

import { NoticesView } from "./notices-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Comunicados" };

export default function NoticesPage() {
  return <NoticesView />;
}
