"use client";

import { useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import * as api from "@/lib/api";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";
import { CHECK_STATUS_LABEL, checkSummary } from "@/lib/income-check";

type State =
  | { kind: "idle" }
  | { kind: "busy" }
  | { kind: "done"; result: api.IncomeCheck }
  | { kind: "error"; message: string };

const BUTTON =
  "border-line bg-surface hover:bg-mist focus-visible:outline-brand rounded-full border px-4 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";

/**
 * Conferência com o Yahoo (opt-in): compara os proventos lançados com o histórico de
 * dividendos do Yahoo e lista o que falta, o que sobra e o que tem valor diferente.
 * Só os códigos dos ativos saem; nada é alterado.
 */
export function YahooCheckPanel() {
  const { hidden, retry } = usePortfolio();
  const [state, setState] = useState<State>({ kind: "idle" });

  const run = async () => {
    setState({ kind: "busy" });
    try {
      setState({ kind: "done", result: await api.checkIncomeWithYahoo() });
    } catch (error) {
      if (error instanceof api.UnauthorizedError) {
        await retry();
        return;
      }
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Não foi possível conferir agora.",
      });
    }
  };

  return (
    <section
      aria-labelledby="conferir-yahoo"
      className="bg-surface flex flex-col gap-3 rounded-2xl p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="max-w-prose">
          <h2 id="conferir-yahoo" className="font-semibold">
            Conferir com o Yahoo
          </h2>
          <p className="text-muted text-sm">
            Compara os proventos lançados nos últimos 24 meses com o histórico de dividendos do
            Yahoo Finance e mostra o que falta, o que sobra e o que tem valor diferente. Envia só os
            códigos dos ativos. Nada é alterado: revise cada linha e corrija no extrato abaixo, se
            for o caso.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void run()}
          disabled={state.kind === "busy"}
          className={BUTTON}
        >
          {state.kind === "busy" ? "Conferindo…" : "Conferir com o Yahoo"}
        </button>
      </div>
      <p
        role="status"
        className={`text-sm empty:hidden ${state.kind === "error" ? "text-loss" : "text-ink"}`}
      >
        {state.kind === "error" ? state.message : ""}
        {state.kind === "done" ? checkSummary(state.result) : ""}
      </p>
      {state.kind === "done" && state.result.items.length > 0 && (
        <>
          <div
            role="region"
            tabIndex={0}
            aria-label="Diferenças com o Yahoo"
            className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
          >
            <table className="w-full min-w-[36rem] text-left text-sm">
              <caption className="sr-only">
                Diferenças entre os proventos lançados e o Yahoo
              </caption>
              <thead className="text-muted text-xs">
                <tr>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Situação
                  </th>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Ativo
                  </th>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Data-ex / pagamento
                  </th>
                  <th scope="col" className="py-1 pr-3 text-right font-medium">
                    Pelo Yahoo
                  </th>
                  <th scope="col" className="py-1 text-right font-medium">
                    Lançado
                  </th>
                </tr>
              </thead>
              <tbody>
                {state.result.items.map((item, index) => (
                  <tr
                    key={`${item.ticker}-${item.ex_date ?? item.pay_date}-${index}`}
                    className="border-line border-t"
                  >
                    <td className="py-1.5 pr-3 font-medium">{CHECK_STATUS_LABEL[item.status]}</td>
                    <td className="py-1.5 pr-3">{item.ticker}</td>
                    <td className="py-1.5 pr-3">
                      {item.ex_date && <span className="block">ex {formatDate(item.ex_date)}</span>}
                      {item.pay_date && (
                        <span className="text-muted block text-xs">
                          pago {formatDate(item.pay_date)}
                        </span>
                      )}
                    </td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">
                      {item.expected ? formatMoney(item.expected, item.currency, hidden) : "—"}
                      {item.quantity && item.per_share && (
                        <span className="text-muted block text-xs">
                          {formatQuantity(item.quantity, hidden)} ×{" "}
                          {hidden ? "•••" : item.per_share}
                        </span>
                      )}
                    </td>
                    <td className="py-1.5 text-right tabular-nums">
                      {item.recorded ? formatMoney(item.recorded, item.currency, hidden) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-muted text-xs">{state.result.disclaimer}</p>
        </>
      )}
    </section>
  );
}
