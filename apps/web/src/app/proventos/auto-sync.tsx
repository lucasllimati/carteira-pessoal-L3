"use client";

import { useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import * as api from "@/lib/api";
import { syncMessage } from "@/lib/income-auto";

type State = { kind: "idle" } | { kind: "busy" } | { kind: "done" | "error"; message: string };

const BUTTON =
  "border-line bg-surface hover:bg-mist focus-visible:outline-brand rounded-full border px-4 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";

/**
 * Proventos automáticos (ADR 0011): um clique busca os proventos anunciados na B3 para
 * os ativos da carteira em uso e estima o valor pela quantidade na data com. Só os
 * códigos de 4 letras saem do computador; o Excel de Movimentação traz o valor exato.
 */
export function AutoSyncPanel({ onDone }: { onDone: () => Promise<void> }) {
  const { retry } = usePortfolio();
  const [state, setState] = useState<State>({ kind: "idle" });

  const run = async () => {
    setState({ kind: "busy" });
    try {
      const result = await api.syncAutoIncome();
      setState({ kind: "done", message: syncMessage(result) });
      await onDone();
    } catch (error) {
      if (error instanceof api.UnauthorizedError) {
        await retry(); // sessão expirada: a moldura leva ao login
        return;
      }
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Não foi possível buscar agora.",
      });
    }
  };

  return (
    <section
      aria-labelledby="proventos-automaticos"
      className="bg-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4"
    >
      <div className="max-w-prose">
        <h2 id="proventos-automaticos" className="font-semibold">
          Proventos automáticos
        </h2>
        <p className="text-muted text-sm">
          Busca os proventos anunciados na B3 para os ativos desta carteira e estima o valor pela
          quantidade que você tinha na data com (o último dia em que era preciso ter o ativo para
          receber; JCP já com o IR retido). Envia só os códigos de 4 letras, como ITSA ou HGLG. Os
          valores são estimados e ficam fora das linhas do Imposto de renda: confira com um
          contador; regras podem mudar.
        </p>
        <p
          role="status"
          className={`mt-1 text-sm empty:hidden ${state.kind === "error" ? "text-loss" : "text-ink"}`}
        >
          {state.kind === "done" || state.kind === "error" ? state.message : ""}
        </p>
      </div>
      <button
        type="button"
        onClick={() => void run()}
        disabled={state.kind === "busy"}
        className={BUTTON}
      >
        {state.kind === "busy" ? "Buscando na B3…" : "Buscar proventos na B3"}
      </button>
    </section>
  );
}
