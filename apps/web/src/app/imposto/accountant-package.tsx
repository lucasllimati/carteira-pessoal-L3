"use client";

import { useState } from "react";

import { accountantReport } from "@/lib/accountant";
import * as api from "@/lib/api";
import { whenFree } from "@/lib/when-free";
import type { Irpf } from "@/lib/api";
import { todayIso } from "@/lib/forms";
import { BTN_PRIMARY, CARD } from "@/components/ui";

/** A apuração anual do exterior começou em 2024 (Lei 14.754/2023). */
const FOREIGN_SINCE = 2024;

type State = { kind: "idle" } | { kind: "busy" } | { kind: "error"; message: string };

/** Baixa um arquivo único com o ano apurado, para entregar ao contador. */
export function AccountantPackage({ irpf, hidden }: { irpf: Irpf; hidden: boolean }) {
  const [state, setState] = useState<State>({ kind: "idle" });

  async function download() {
    setState({ kind: "busy" });
    try {
      // Um de cada vez: o servidor faz um relatório por pessoa.
      const monthly = await whenFree(api.getMonthlyTax);
      const foreign =
        irpf.year < FOREIGN_SINCE ? null : await whenFree(() => api.getForeignTax(irpf.year));
      const html = accountantReport({ irpf, monthly, foreign, generatedOn: todayIso() });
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
    <section aria-labelledby="contador" className={`${CARD} items-start`}>
      <h2 id="contador" className="font-display text-lg font-semibold">
        Pacote para o contador
      </h2>
      <p className="text-muted max-w-prose text-sm">
        Um arquivo com Bens e Direitos, rendimentos, DARFs, prejuízo a compensar, aluguel de ações e
        exterior de {irpf.year}. Abre no navegador e pode ser salvo em PDF. Ele leva seus valores:
        envie só para quem deve ver.
      </p>
      <button
        type="button"
        onClick={() => void download()}
        disabled={hidden || state.kind === "busy"}
        className={BTN_PRIMARY}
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
