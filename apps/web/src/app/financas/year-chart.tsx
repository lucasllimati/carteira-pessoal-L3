"use client";

import { ColumnChart } from "@/components/charts/column-chart";
import type { ProjectionMonth } from "@/lib/api";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";

/** Um mês da projeção com as contas que a tela já fez (totais, folga, o que tem orçamento). */
export type YearRow = Pick<ProjectionMonth, "month" | "installments" | "budget"> & {
  planned: string;
  total: string;
  hasBudget: boolean;
  room: string;
  inside: string;
  outside: string;
};

/**
 * Colunas dos próximos 12 meses. Com orçamento em algum mês (`byBudget`), cada coluna se
 * divide no "Previsto com orçamento" e no "Sem orçamento", e o traço do orçamento vale para a
 * parte de baixo: é a mesma conta do "▲ previsto acima" da tabela. Sem nenhum orçamento, a
 * divisão é a de sempre: previsto e recorrentes, e parcelas.
 */
export function YearChart({
  rows,
  byBudget,
  hidden,
}: {
  rows: YearRow[];
  byBudget: boolean;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <ColumnChart
      extraNames={
        byBudget
          ? ["Total do mês", "Parcelas", "Folga no orçamento"]
          : ["Total do mês", "Folga no orçamento"]
      }
      ariaLabel={
        byBudget
          ? "Gastos previstos por mês, com e sem orçamento, e o orçamento, em reais"
          : "Gastos previstos, recorrentes e parcelas por mês, em reais"
      }
      stacked
      footer={byBudget ? { total: [0, 1, 3, 4], mean: [3] } : { total: [0, 1, 3], mean: [3] }}
      heightClass="h-48"
      hidden={hidden}
      series={
        byBudget
          ? [
              { name: "Previsto com orçamento", colorClass: "bg-series-1" },
              // Só `series-1` e `series-2` passaram no validador de cores; cinza foi recusado.
              { name: "Sem orçamento", colorClass: "bg-series-2" },
              { name: "Orçamento", colorClass: "bg-ink", kind: "mark" },
            ]
          : [
              { name: "Previsto e recorrentes", colorClass: "bg-series-1" },
              { name: "Parcelas", colorClass: "bg-series-2" },
              { name: "Orçamento", colorClass: "bg-ink", kind: "mark" },
            ]
      }
      markers={rows.map((r) => (r.hasBudget ? toChartNumber(r.budget) : null))}
      formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
      columns={rows.map((r) => ({
        key: r.month,
        label: formatMonth(r.month),
        title: formatMonthLong(r.month),
        values: byBudget
          ? [toChartNumber(r.inside), toChartNumber(r.outside)]
          : [toChartNumber(r.planned), toChartNumber(r.installments)],
        texts: [
          money(byBudget ? r.inside : r.planned),
          money(byBudget ? r.outside : r.installments),
          r.hasBudget ? money(r.budget) : "não definido",
        ],
        extras: byBudget
          ? [money(r.total), money(r.installments), r.hasBudget ? money(r.room) : "—"]
          : [money(r.total), r.hasBudget ? money(r.room) : "—"],
      }))}
    />
  );
}
