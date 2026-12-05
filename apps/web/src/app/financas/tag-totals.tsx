"use client";

import { useCallback } from "react";

import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatMoney } from "@/lib/format";

/** Quanto saiu e entrou por etiqueta no ano do mês escolhido. */
export function TagTotals({
  year,
  version,
  hidden,
}: {
  year: number;
  /** Muda quando uma etiqueta é salva, para recarregar. */
  version: number;
  hidden: boolean;
}) {
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `version` só força a releitura
  const load = useCallback(() => api.getTagTotals(year), [year, version]);
  const totals = useResource(load);

  if (totals.state.kind === "loading") return null;
  if (totals.state.kind === "error") {
    return <LoadError message={totals.state.message} onRetry={totals.reload} />;
  }
  if (totals.state.data.length === 0) return null;
  return (
    <section aria-labelledby="etiquetas" className="bg-surface flex flex-col gap-2 rounded-2xl p-5">
      <h2 id="etiquetas" className="font-display text-lg font-semibold">
        Etiquetas em {year}
      </h2>
      <p className="text-muted text-sm">
        Soma do ano inteiro, sem transferências. Serve para juntar uma viagem ou o que você quer
        levar para a declaração (o app não decide o que é dedutível).
      </p>
      <ul className="divide-line divide-y text-sm">
        {totals.state.data.map((t) => (
          <li
            key={`${t.tag}-${t.currency}`}
            className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2"
          >
            <span className="font-semibold">
              {t.tag}{" "}
              <span className="text-muted font-normal">
                · {t.count} lançamento{t.count === 1 ? "" : "s"}
              </span>
            </span>
            <span className="tabular-nums">
              saiu {formatMoney(t.spent, t.currency, hidden)}
              {t.received !== "0.00" && ` · entrou ${formatMoney(t.received, t.currency, hidden)}`}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
