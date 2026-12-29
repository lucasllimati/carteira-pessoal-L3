import type { Metadata } from "next";

import { ReceiptsFolder } from "./receipts-folder";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Comprovantes do ano" };

export default function ComprovantesPage() {
  return <ReceiptsFolder />;
}
