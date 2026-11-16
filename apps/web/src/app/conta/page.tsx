import type { Metadata } from "next";

import { AccountView } from "./account-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Conta e privacidade" };

export default function ContaPage() {
  return <AccountView />;
}
