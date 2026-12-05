"use client";

import { useState } from "react";

import { accountantReport } from "@/lib/accountant";
import * as api from "@/lib/api";
import type { Irpf } from "@/lib/api";
import { todayIso } from "@/lib/forms";

type State = { kind: "idle" } | { kind: "busy" } | { kind: "error"; message: string };

/** Baixa um arquivo único com o ano apurado, para entregar ao contador. */
export function AccountantPackage({ irpf, hidden }: { irpf: Irpf; hidden: boolean }) {
  const [state, setState] = useState<State>({ kind: "idle" });

  async function download() {
    setState({ kind: "busy" });
    try {
      const monthly = await api.getMonthlyTax();
      const html = accountantReport({ irpf, monthly, generatedOn: todayIso() });
      const url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `declaracao-${irpf.year}.html`;
      link.click();
      URL.revokeObjectURL(url);
      setState({ kind: "idle" });
    } catch (error) {
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Não foi possível montar o arquivo.",
      });
    }
  }

  return (
    <section
      aria-labelledby="contador"
      className="bg-surface flex flex-col items-start gap-3 rounded-2xl p-5 sm:p-6"
    >
      <h2 id="contador" className="font-display text-lg font-semibold">
        Pacote para o contador
      </h2>
      <p className="text-muted max-w-prose text-sm">
        Um arquivo com Bens e Direitos, rendimentos e DARFs de {irpf.year}. Abre no navegador e pode
        ser salvo em PDF. Ele leva seus valores: envie só para quem deve ver.
      </p>
      <button
        type="button"
        onClick={() => void download()}
        disabled={hidden || state.kind === "busy"}
        className="bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand rounded-full px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60"
      >
        {state.kind === "busy" ? "Montando…" : `Baixar ${irpf.year}`}
      </button>
      {hidden && <p className="text-muted text-sm">Mostre os valores para baixar.</p>}
      {state.kind === "error" && (
        <p role="alert" className="text-loss text-sm">
          {state.message}
        </p>
      )}
    </section>
  );
}
