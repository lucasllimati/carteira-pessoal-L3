import type { Metadata } from "next";

import { ReceiveView } from "./receive-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Arquivo recebido" };

export default function ReceberPage() {
  return <ReceiveView />;
}
