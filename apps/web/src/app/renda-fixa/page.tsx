import type { Metadata } from "next";
import { Suspense } from "react";

import { HoldingsView } from "./holdings-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Renda fixa e outros" };

export default function RendaFixaPage() {
  // A visão lê ?novo=1 (useSearchParams), que pede um limite de Suspense.
  return (
    <Suspense fallback={null}>
      <HoldingsView />
    </Suspense>
  );
}
