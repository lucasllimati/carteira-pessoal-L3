import type { Metadata } from "next";

import { PeopleStatement } from "./people-statement";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Extrato por pessoa" };

export default function PessoasPage() {
  return <PeopleStatement />;
}
