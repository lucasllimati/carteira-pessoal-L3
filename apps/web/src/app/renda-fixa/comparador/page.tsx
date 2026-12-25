import type { Metadata } from "next";

import { ComparatorView } from "./comparator-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Comparador de renda fixa" };

export default function ComparadorPage() {
  return <ComparatorView />;
}
