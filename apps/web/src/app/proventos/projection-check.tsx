"use client";

import { useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { FIELD, LABEL } from "@/components/ui";
import type { IncomeCheckedMonth } from "@/lib/api";
import {
  type CurrencyCode,
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { checkSummary, differencePct } from "@/lib/income-projection";
import { count } from "@/lib/plural";

import { Change } from "./history-card";

/**
 * A projeção acerta? Nos meses fechados, o que se teria projetado na véspera, só com o que se
 * sabia, ao lado do que caiu. Um mês escolhido abre por ativo.
 */
export function ProjectionCheck({
  months,
  currency,
  hidden,
}: {
  months: readonly IncomeCheckedMonth[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const [chosen, setChosen] = useState("");
  const summary = checkSummary(months);
  if (summary === null) return null;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const month = months.find((m) => m.month === chosen);
  return (
    <div className="border-line flex flex-col gap-3 border-t pt-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-xl">
          <h3 className="font-semibold">Projetado e o que caiu</h3>
          <p className="text-muted text-sm">
            Nos últimos {count(months.length, "mês fechado", "meses fechados")}, a projeção normal
            daria {money(summary.projected)}, a pessimista {money(summary.low)}, e caíram{" "}
            <strong className="text-ink">{money(summary.received)}</strong> (
            <Change value={summary.difference} hidden={hidden} /> contra a normal). A projeção de
            cada mês usa só o que se sabia na véspera dele e as cotas daquele dia.
          </p>
        </div>
        <label className={LABEL}>
          Abrir um mês
          <select
            className={FIELD}
            value={month?.month ?? ""}
            onChange={(e) => setChosen(e.target.value)}
          >
            <option value="">Nenhum</option>
            {[...months].reverse().map((m) => (
              <option key={m.month} value={m.month}>
                {formatMonthLong(m.month)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <ColumnChart
        hidden={hidden}
        heightClass="h-40"
        ariaLabel="O que caiu em cada mês fechado e o que se projetava"
        series={[
          { name: "Caiu", colorClass: "bg-series-1" },
          { name: "Projeção normal", colorClass: "bg-ink", kind: "mark" },
        ]}
        markers={months.map((m) => toChartNumber(m.projected))}
        extraNames={["Projeção pessimista"]}
        formatTick={(value) => formatCompactMoney(value, currency, hidden)}
        columns={months.map((m) => ({
          key: m.month,
          label: formatMonth(m.month),
          title: formatMonthLong(m.month),
          values: [toChartNumber(m.received)],
          texts: [money(m.received), money(m.projected)],
          extras: [money(m.low)],
        }))}
      />
      {month && (
        <div
          tabIndex={0}
          role="region"
          aria-label={`${formatMonthLong(month.month)}: projetado e recebido por ativo`}
          className="focus-visible:outline-brand max-h-96 overflow-auto rounded-lg focus-visible:outline-2"
        >
          <table className="w-full min-w-[32rem] text-sm tabular-nums">
            <thead className="text-muted text-xs">
              <tr>
                <th scope="col" className="py-2 text-left font-medium">
                  Ativo
                </th>
                {["Projeção normal", "Pessimista", "Caiu", "Diferença"].map((name) => (
                  <th key={name} scope="col" className="py-2 pl-3 text-right font-medium">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {month.assets.map((a) => (
                <tr key={a.ticker}>
                  <th scope="row" className="py-2 text-left font-semibold">
                    {a.ticker}
                    {a.projected === "0.00" && (
                      <span className="text-muted block text-xs font-normal">não era esperado</span>
                    )}
                    {a.received === "0.00" && (
                      <span className="text-muted block text-xs font-normal">não pagou</span>
                    )}
                  </th>
                  <td className="py-2 pl-3 text-right">{money(a.projected)}</td>
                  <td className="py-2 pl-3 text-right">{money(a.low)}</td>
                  <td className="py-2 pl-3 text-right">{money(a.received)}</td>
                  <td className="py-2 pl-3 text-right">
                    <Change value={differencePct(a.received, a.projected)} hidden={hidden} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
