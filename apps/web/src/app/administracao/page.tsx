import type { Metadata } from "next";

import { AdminView } from "./admin-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Administração" };

export default function AdministracaoPage() {
  return <AdminView />;
}
