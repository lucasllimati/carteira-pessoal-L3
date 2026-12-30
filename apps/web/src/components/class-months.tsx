"use client";

import type { CustomClass, MonthlyGains } from "@/lib/api";
import { classColor, classKey } from "@/lib/class-key";
import {
  type CurrencyCode,
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { classMonths, monthTotals } from "@/lib/monthly-gains";

import { ColumnChart } from "./charts/column-chart";

/** Quanto cada tipo somou ou tirou em cada mês, abaixo de "De onde veio o ganho". */
export function ClassMonths({
  months,
  currency,
  hidden,
  custom = [],
}: {
  months: MonthlyGains["months"];
  currency: CurrencyCode;
  hidden: boolean;
  custom?: CustomClass[];
}) {
  const types = classMonths(months).filter((t) => t.gains.some((g) => toChartNumber(g) !== 0));
  const totals = monthTotals(months);
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <div className="flex flex-col gap-3">
      <div>
        <h3 className="font-display text-lg font-semibold">Quanto cada tipo somou por mês</h3>
        <p className="text-muted text-sm">
          Acima da linha, o tipo ganhou no mês; abaixo, perdeu. Proventos incluídos.
        </p>
      </div>
      <ColumnChart
        key={types.map((t) => classKey(t.item)).join()}
        signed
        hidden={hidden}
        heightClass="h-48"
        ariaLabel="Ganho de cada tipo por mês"
        series={[
          ...types.map((t) => ({
            name: t.name,
            colorClass: "",
            color: classColor(t.item, custom),
          })),
          { name: "Total do mês", colorClass: "bg-ink", kind: "mark" as const },
        ]}
        markers={totals.map((m) => toChartNumber(m.gain))}
        formatTick={(value) => formatCompactMoney(value, currency, hidden)}
        columns={totals.map((m, i) => ({
          key: m.month,
          label: formatMonth(m.month),
          title: formatMonthLong(m.month),
          values: types.map((t) => toChartNumber(t.gains[i])),
          texts: [...types.map((t) => money(t.gains[i])), money(m.gain)],
        }))}
      />
    </div>
  );
}
