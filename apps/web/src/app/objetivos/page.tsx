import type { Metadata } from "next";

import { ObjectivesView } from "./objectives-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Objetivos" };

export default function ObjectivesPage() {
  return <ObjectivesView />;
}
