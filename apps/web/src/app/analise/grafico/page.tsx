import type { Metadata } from "next";
import { Suspense } from "react";

import { Pulse } from "@/components/card";

import { ChartView } from "./chart-view";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar).
export const instant = false;

export const metadata: Metadata = { title: "Gráfico" };

export default function ChartPage() {
  return (
    <Suspense fallback={<Pulse label="Abrindo o gráfico…" className="bg-mist h-96 rounded-2xl" />}>
      <ChartView />
    </Suspense>
  );
}
