import type { Metadata } from "next";

import { FamilySheet } from "./family-sheet";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Folha para a família" };

export default function FolhaPage() {
  return <FamilySheet />;
}
