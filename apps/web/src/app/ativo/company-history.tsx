"use client";

import { useCallback } from "react";

import { Pulse } from "@/components/card";
import { ColumnChart } from "@/components/charts/column-chart";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { companyYears } from "@/lib/company-history";
import { formatCompactMoney, formatShare } from "@/lib/format";

/** Lucro e patrimônio da empresa nos últimos cinco exercícios, dentro do cartão do balanço. */
export function CompanyHistory({ ticker }: { ticker: string }) {
  const load = useCallback(() => api.getCompanyHistory(ticker), [ticker]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") {
    return <Pulse label="Lendo cinco anos de balanços…" className="bg-mist h-56 rounded-xl" />;
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <CompanyHistoryBody years={state.data.years} />;
}

export function CompanyHistoryBody({ years }: { years: api.CompanyYear[] }) {
  const rows = companyYears(years);
  if (rows.length < 2) return null;
  const losses = rows.some((row) => row.profit < 0);
  const money = (value: number) => formatCompactMoney(value, "BRL");
  return (
    <section
      aria-labelledby="lucro-cinco-anos"
      className="border-line flex flex-col gap-3 border-t pt-4"
    >
      <div>
        <h3 id="lucro-cinco-anos" className="font-semibold">
          Lucro em {rows.length} anos
        </h3>
        <p className="text-muted text-sm">
          Da empresa inteira, e não por ação: assim um desdobramento não muda a comparação.
          {losses && " Abaixo do eixo é prejuízo."}
        </p>
      </div>
      <ColumnChart
        table={false}
        diverging={losses}
        heightClass="h-44"
        barClass="max-w-10"
        columnName="Ano"
        ariaLabel="Lucro da empresa por ano, em reais"
        series={[
          { name: "Lucro", colorClass: "bg-series-1" },
          ...(losses ? [{ name: "Prejuízo", colorClass: "bg-loss" }] : []),
        ]}
        extraNames={["Patrimônio", "Lucro sobre o patrimônio"]}
        formatTick={money}
        columns={rows.map((row) => ({
          key: String(row.year),
          label: String(row.year),
          title: String(row.year),
          values: [Math.max(row.profit, 0), ...(losses ? [Math.max(-row.profit, 0)] : [])],
          texts: [
            row.profit >= 0 ? money(row.profit) : "—",
            ...(losses ? [row.profit < 0 ? money(row.profit) : "—"] : []),
          ],
          extras: [money(row.equity), row.roe === null ? "—" : formatShare(row.roe)],
        }))}
      />
      <div
        tabIndex={0}
        role="region"
        aria-label="Lucro e patrimônio por ano (role para os lados)"
        className="focus-visible:outline-brand overflow-x-auto rounded-lg focus-visible:outline-2"
      >
        <table className="w-full min-w-[26rem] text-sm tabular-nums">
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className="py-2 text-left font-medium">
                Ano
              </th>
              {["Lucro", "Contra o ano anterior", "Patrimônio", "Lucro ÷ patrimônio"].map(
                (name) => (
                  <th key={name} scope="col" className="py-2 pl-3 text-right font-medium">
                    {name}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {[...rows].reverse().map((row) => (
              <tr key={row.year}>
                <th scope="row" className="py-2 text-left font-semibold">
                  {row.year}
                </th>
                <td className={`py-2 pl-3 text-right ${row.profit < 0 ? "text-loss" : ""}`}>
                  {money(row.profit)}
                </td>
                <td className="py-2 pl-3 text-right">{row.change ?? "—"}</td>
                <td className="py-2 pl-3 text-right">{money(row.equity)}</td>
                <td className="py-2 pl-3 text-right">
                  {row.roe === null ? "—" : formatShare(row.roe)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
