import type { Metadata } from "next";
import { Suspense } from "react";

import { AssetView } from "./asset-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Ativo" };

export default function AtivoPage() {
  // A visão lê ?codigo= (useSearchParams), que pede um limite de Suspense.
  return (
    <Suspense fallback={null}>
      <AssetView />
    </Suspense>
  );
}
