import type { Metadata } from "next";

import { PortfoliosView } from "./portfolios-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Carteiras" };

export default function CarteirasPage() {
  return <PortfoliosView />;
}
