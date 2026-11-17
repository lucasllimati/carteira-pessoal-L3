import type { Metadata } from "next";

import { EntriesView } from "./entries-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Lançamentos" };

export default function LancamentosPage() {
  return <EntriesView />;
}
