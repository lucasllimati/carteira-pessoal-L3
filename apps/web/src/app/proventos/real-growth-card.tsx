"use client";

import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatMoney, formatMonthLong, formatPercent, toChartNumber } from "@/lib/format";

/** A renda cresceu de verdade? Some sem 24 meses de proventos. */
export function RealGrowthCard({ hidden }: { hidden: boolean }) {
  const { state } = useResource(api.getRealGrowth);
  if (state.kind !== "ready" || state.data === null) return null;
  return <RealGrowth growth={state.data} hidden={hidden} />;
}

/** "Cresceu 5,0% acima da inflação", "ficou igual" ou "perdeu". */
export function growthText(realPct: string): string {
  const value = toChartNumber(realPct);
  if (value === 0) return "Sua renda de proventos só acompanhou a inflação.";
  const size = `${realPct.replace("-", "").replace(".", ",")}%`;
  return value > 0
    ? `Sua renda de proventos cresceu ${size} acima da inflação.`
    : `Sua renda de proventos perdeu ${size} para a inflação.`;
}

export function RealGrowth({ growth, hidden }: { growth: api.RealGrowth; hidden: boolean }) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const rows = [
    { label: "Como caiu na conta", before: growth.before, now: growth.now, pct: growth.pct },
    {
      label: `A preços de ${formatMonthLong(growth.last)}`,
      before: growth.before_real,
      now: growth.now_real,
      pct: growth.real_pct,
    },
  ];
  return (
    <section aria-labelledby="renda-real" className={CARD}>
      <div>
        <h2 id="renda-real" className={CARD_TITLE}>
          A renda cresceu de verdade?
        </h2>
        <p className={SUBTITLE}>
          Proventos em reais de {formatMonthLong(growth.first)} a {formatMonthLong(growth.last)},
          contra os 12 meses anteriores, corrigidos pelo IPCA.
        </p>
      </div>
      {!hidden && <p className="font-medium">{growthText(growth.real_pct)}</p>}
      <table className="w-full text-sm tabular-nums">
        <caption className="sr-only">Proventos de cada período, em reais</caption>
        <thead className="text-muted">
          <tr>
            <td />
            {["Antes", "Agora", "Mudou"].map((label) => (
              <th key={label} scope="col" className="py-1 pl-2 text-right font-medium">
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-line divide-y">
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row" className="py-2 text-left font-normal">
                {row.label}
              </th>
              <td className="py-2 pl-2 text-right">{money(row.before)}</td>
              <td className="py-2 pl-2 text-right">{money(row.now)}</td>
              <td className="py-2 pl-2 text-right">{formatPercent(row.pct, hidden)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-muted text-xs">
        A renda também cresce porque você comprou mais: não é só o aumento de cada ativo.
      </p>
    </section>
  );
}
