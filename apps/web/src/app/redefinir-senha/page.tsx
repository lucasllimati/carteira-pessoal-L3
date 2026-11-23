import type { Metadata } from "next";

import { ResetView } from "./reset-view";

export const metadata: Metadata = {
  title: "Redefinir senha",
  // O link leva um token: a página não entra em buscadores nem passa a URL adiante.
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default function RedefinirSenhaPage() {
  return <ResetView />;
}
