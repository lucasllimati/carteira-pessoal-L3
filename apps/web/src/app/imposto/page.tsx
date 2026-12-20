import type { Metadata } from "next";
import { Suspense } from "react";

import { TaxView } from "./tax-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Imposto de renda" };

export default function ImpostoPage() {
  // ?aba=irpf abre a declaração (vem da tela do ativo); useSearchParams pede Suspense.
  return (
    <Suspense fallback={null}>
      <TaxView />
    </Suspense>
  );
}
