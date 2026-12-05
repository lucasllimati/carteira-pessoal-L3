import type { Metadata } from "next";

import { AgendaView } from "./agenda-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Agenda" };

export default function AgendaPage() {
  return <AgendaView />;
}
