import type { Metadata } from "next";
import { Suspense } from "react";

import { EntriesView } from "./entries-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Compras e vendas" };

export default function LancamentosPage() {
  // A visão lê ?novo=1 (useSearchParams), que pede um limite de Suspense.
  return (
    <Suspense fallback={null}>
      <EntriesView />
    </Suspense>
  );
}
