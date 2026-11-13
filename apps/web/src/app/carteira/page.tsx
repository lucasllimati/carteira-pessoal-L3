import type { Metadata } from "next";

import { PositionsView } from "./positions-view";

export const metadata: Metadata = { title: "Posições" };

export default function CarteiraPage() {
  return <PositionsView />;
}
