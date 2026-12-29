import type { Metadata } from "next";

import { PositionCheck } from "./position-check";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Conferir posição com a B3" };

export default function ConferirPosicaoPage() {
  return <PositionCheck />;
}
