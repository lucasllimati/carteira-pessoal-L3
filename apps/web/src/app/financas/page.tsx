import type { Metadata } from "next";
import { Suspense } from "react";

import { FinanceView } from "./finance-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Finanças" };

export default function FinancasPage() {
  // A visão lê ?aba= (useSearchParams), que pede um limite de Suspense.
  return (
    <Suspense fallback={null}>
      <FinanceView />
    </Suspense>
  );
}
