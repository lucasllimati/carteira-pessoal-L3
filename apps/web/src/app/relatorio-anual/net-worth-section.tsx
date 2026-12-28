"use client";

import { LoadError } from "@/components/load-error";
import { CARD } from "@/components/ui";
import type { useResource } from "@/components/use-resource";
import type * as api from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { moreOrLess } from "@/lib/month-average";
import { netWorthYear, type YearPart } from "@/lib/net-worth-year";

/** Tudo o que a pessoa tem, no começo e no fim do ano: a bolsa sozinha conta só uma parte. */
export function NetWorthSection({
  wealth: { state, reload },
  year,
  today,
  hidden,
}: {
  wealth: ReturnType<typeof useResource<api.NetWorthPoint[]>>;
  year: number;
  today: string;
  hidden: boolean;
}) {
  return (
    <section aria-labelledby="ano-patrimonio" className="flex flex-col gap-3">
      <h2 id="ano-patrimonio" className="font-display text-lg font-semibold">
        O patrimônio todo
      </h2>
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <NetWorthYear
          parts={netWorthYear(state.data, year, today)}
          year={year}
          partial={year === Number(today.slice(0, 4))}
          hidden={hidden}
        />
      )}
    </section>
  );
}

export function NetWorthYear({
  parts,
  year,
  partial,
  hidden,
}: {
  parts: YearPart[] | null;
  year: number;
  partial: boolean;
  hidden: boolean;
}) {
  if (parts === null) {
    return <p className="text-muted text-sm">Sem histórico do patrimônio em {year}.</p>;
  }
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <div className={CARD}>
      <table className="w-full text-left text-sm">
        <thead className="text-muted">
          <tr>
            <th scope="col" className="py-1.5 font-medium">
              <span className="sr-only">Parte</span>
            </th>
            <th scope="col" className="py-1.5 pl-3 text-right font-medium">
              No início
            </th>
            <th scope="col" className="py-1.5 pl-3 text-right font-medium">
              {partial ? "Hoje" : "No fim"}
            </th>
          </tr>
        </thead>
        <tbody className="divide-line divide-y tabular-nums">
          {parts.map((part) => (
            <tr key={part.label} className={part.label === "Total" ? "font-semibold" : ""}>
              <th scope="row" className="py-2 font-medium">
                {part.label}
                {part.diff !== null && !hidden && (
                  <span className="text-muted block font-normal">
                    {moreOrLess(part.diff, money) ?? "igual"}
                  </span>
                )}
              </th>
              <td className="text-muted py-2 pl-3 text-right align-top whitespace-nowrap">
                {part.start === null ? "—" : money(part.start)}
              </td>
              <td className="py-2 pl-3 text-right align-top whitespace-nowrap">
                {money(part.end)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-muted text-xs">
        Em reais. O dinheiro que você guardou no caminho também conta: isto é tamanho, não
        rentabilidade.
      </p>
    </div>
  );
}
