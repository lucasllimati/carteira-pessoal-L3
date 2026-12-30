"use client";

import { useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { Segmented } from "@/components/segmented";
import type { CustomClass, MonthFlow, Position, TradeSide } from "@/lib/api";
import { classColor } from "@/lib/class-key";
import { subtractMoney, sumMoney } from "@/lib/decimal";
import {
  type CurrencyCode,
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatSignedMoney,
  toChartNumber,
} from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { flowsOfKind, kindsOf, type Moved, yearPair } from "@/lib/trade-breakdown";
import { flowColumns } from "@/lib/trade-periods";

function SideChoice({ side, onChange }: { side: TradeSide; onChange: (s: TradeSide) => void }) {
  return (
    <Segmented
      label="Compras ou vendas"
      value={side}
      onChange={onChange}
      options={[
        { value: "buy", label: "Compras" },
        { value: "sell", label: "Vendas" },
      ]}
    />
  );
}

type Shared = { moved: Moved[]; currency: CurrencyCode; hidden: boolean };

/** As compras (ou as vendas) de cada mês, divididas pelo tipo do ativo. */
export function ByKind({
  months,
  moved,
  positions,
  custom,
  currency,
  hidden,
}: Shared & { months: MonthFlow[]; positions: Position[]; custom: CustomClass[] }) {
  const [side, setSide] = useState<TradeSide>("buy");
  const inPeriod = new Set(months.map((m) => m.month));
  const mine = moved.filter((m) => m.side === side && inPeriod.has(m.month));
  const kinds = kindsOf(mine, positions);
  const columns = kinds.map((kind) => flowColumns(flowsOfKind(months, mine, kind.key, side)));
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <div className="flex flex-col gap-4">
      <SideChoice side={side} onChange={setSide} />
      {kinds.length === 0 ? (
        <p className="text-muted text-sm">
          {side === "buy" ? "Nenhuma compra" : "Nenhuma venda"} no período.
        </p>
      ) : (
        <ColumnChart
          stacked
          hidden={hidden}
          ariaLabel={`${side === "buy" ? "Compras" : "Vendas"} por tipo de ativo`}
          extraNames={["Total"]}
          footer={{ total: [...kinds.map((_, i) => i), kinds.length], mean: [] }}
          series={kinds.map((kind) => ({
            name: kind.name,
            colorClass: "",
            color: kind.item ? classColor(kind.item, custom) : "var(--cat-other)",
          }))}
          formatTick={(value) => formatCompactMoney(value, currency, hidden)}
          columns={columns[0].map((column, i) => {
            const amounts = columns.map((of) => of[i].bought);
            return {
              key: column.key,
              label: column.label,
              title: column.title,
              values: amounts.map(toChartNumber),
              texts: amounts.map(money),
              extras: [money(sumMoney(amounts))],
            };
          })}
        />
      )}
    </div>
  );
}

/** Este ano contra o anterior: os totais até o mesmo dia e, em cada mês, um traço no ano passado. */
export function YearAgainst({ moved, currency, hidden }: Shared) {
  const [side, setSide] = useState<TradeSide>("buy");
  const pair = yearPair(moved, side, todayIso());
  const money = (value: string) => formatMoney(value, currency, hidden);
  const stat = (label: string, now: string, before: string) => ({
    label,
    value: money(now),
    note: `${money(before)} até este dia em ${pair.year - 1} (${formatSignedMoney(subtractMoney(now, before), currency, hidden)})`,
  });
  return (
    <div className="flex flex-col gap-4">
      <StatRow
        stats={[
          stat(`Comprado em ${pair.year}`, pair.now.bought, pair.before.bought),
          stat(`Vendido em ${pair.year}`, pair.now.sold, pair.before.sold),
          stat(
            "Compras menos vendas",
            subtractMoney(pair.now.bought, pair.now.sold),
            subtractMoney(pair.before.bought, pair.before.sold),
          ),
        ]}
      />
      <SideChoice side={side} onChange={setSide} />
      <ColumnChart
        hidden={hidden}
        ariaLabel={`${side === "buy" ? "Compras" : "Vendas"} de cada mês de ${pair.year} e de ${pair.year - 1}`}
        series={[
          { name: `${pair.year}`, colorClass: "bg-series-1" },
          { name: `${pair.year - 1}`, colorClass: "bg-ink", kind: "mark" },
        ]}
        maxLabels={12}
        markers={pair.months.map((m) => toChartNumber(m.before))}
        footer={{ total: [0, 1], mean: [] }}
        formatTick={(value) => formatCompactMoney(value, currency, hidden)}
        columns={pair.months.map((m) => ({
          key: m.month,
          label: formatMonth(m.month).slice(0, 3),
          title: formatMonthLong(m.month),
          values: [toChartNumber(m.now)],
          texts: [m.future ? "ainda não chegou" : money(m.now), money(m.before)],
        }))}
      />
    </div>
  );
}
