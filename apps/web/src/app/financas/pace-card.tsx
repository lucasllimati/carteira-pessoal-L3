"use client";

import { IndexChart } from "@/components/charts/index-chart";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { FinanceInsights } from "@/lib/api";
import {
  formatCompactMoney,
  formatDate,
  formatDay,
  formatMoney,
  toChartNumber,
} from "@/lib/format";
import { paceReading } from "@/lib/insights-month";
import { count } from "@/lib/plural";

/** O gasto acumulado do mês, dia a dia, contra o normal da própria pessoa. */
export function PaceCard({ pace, hidden }: { pace: FinanceInsights["pace"]; hidden: boolean }) {
  const now = paceReading(pace);
  if (now === null || now.normal === null) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const title = hidden
    ? "Gasto do mês contra o normal"
    : now.side === "same"
      ? "Você está gastando o de sempre"
      : `Você gastou ${money(now.gap)} a ${now.side === "more" ? "mais" : "menos"} que o normal`;
  return (
    <section aria-labelledby="ritmo-mes" className={CARD}>
      <div>
        <h2 id="ritmo-mes" className={CARD_TITLE}>
          {title}
        </h2>
        <p className={SUBTITLE}>
          Até {formatDate(now.day)} foram {money(now.spent)}; no mesmo ponto do mês, o normal é{" "}
          {money(now.normal)} (média de {count(pace.months, "mês fechado", "meses fechados")}).
        </p>
      </div>
      {hidden ? (
        <p className="text-muted py-6 text-center text-sm">
          Gráfico escondido junto com os valores.
        </p>
      ) : (
        <IndexChart
          dates={pace.days.map((d) => d.day)}
          labels={pace.days.map((d) => String(Number(d.day.slice(8))))}
          titles={pace.days.map((d) => formatDay(d.day))}
          series={[
            {
              key: "mes",
              name: "Este mês",
              color: "var(--series-1)",
              main: true,
              values: pace.days.map((d) => (d.spent === null ? null : toChartNumber(d.spent))),
              texts: pace.days.map((d) => (d.spent === null ? "—" : money(d.spent))),
            },
            {
              key: "normal",
              name: "Normal",
              color: "var(--series-2)",
              values: pace.days.map((d) => toChartNumber(d.normal ?? "0")),
              texts: pace.days.map((d) => money(d.normal ?? "0.00")),
            },
          ]}
          ariaLabel="Gasto acumulado no mês e o normal, dia a dia"
          heightClass="h-48"
          baseline={0}
          formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
        />
      )}
    </section>
  );
}
