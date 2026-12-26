"use client";

import { useState } from "react";

import { IndexChart, type IndexSeries } from "@/components/charts/index-chart";
import { StatRow, type Stat } from "@/components/charts/stat-row";
import { Segmented } from "@/components/segmented";
import type { FundHistory, FundMonth } from "@/lib/api";
import { formatMonth, formatMonthLong, formatPerUnit, toChartNumber } from "@/lib/format";
import { extremes, formatPriceToBook, yearChange } from "@/lib/fund-report";

type View = "ratio" | "values";

// O gráfico trabalha em base 100: P/VP 1,00 é a linha 100, e R$ 1,00 são 100 centavos.
const SCALE = 100;
const scaled = (value: string | null) => (value === null ? null : toChartNumber(value) * SCALE);
const ratioText = (value: string | null) =>
  value === null ? "—" : formatPriceToBook(toChartNumber(value));
const moneyText = (value: string | null) =>
  value === null ? "—" : formatPerUnit(value, "BRL", false);

function seriesOf(view: View, months: FundMonth[]): IndexSeries[] {
  if (view === "ratio") {
    return [
      {
        key: "ratio",
        name: "P/VP",
        color: "var(--series-1)",
        main: true,
        values: months.map((m) => scaled(m.price_to_book)),
        texts: months.map((m) => ratioText(m.price_to_book)),
      },
    ];
  }
  const book: IndexSeries = {
    key: "book",
    name: "Valor patrimonial da cota",
    color: "var(--series-1)",
    main: true,
    values: months.map((m) => scaled(m.book_value)),
    texts: months.map((m) => moneyText(m.book_value)),
  };
  if (months.every((m) => m.price === null)) return [book];
  const price: IndexSeries = {
    key: "price",
    name: "Preço no fim do mês",
    color: "var(--cat-1)",
    values: months.map((m) => scaled(m.price)),
    texts: months.map((m) => moneyText(m.price)),
  };
  return [book, price];
}

/** Valor patrimonial, preço e P/VP de cada mês, na cota de hoje. Dado público da CVM. */
export function FundHistoryBody({ data }: { data: FundHistory }) {
  const { months, average_price_to_book: average } = data;
  const [view, setView] = useState<View>("ratio");
  if (months.length === 0) {
    return <p className="text-sm">A CVM não tem meses anteriores deste fundo.</p>;
  }
  const range = extremes(months);
  const shown = range === null ? "values" : view;
  const change = yearChange(months);
  const stats: Stat[] = [];
  if (range !== null && average !== null) {
    stats.push(
      { label: "P/VP médio", value: ratioText(average), note: "Média dos meses do gráfico" },
      {
        label: "Menor P/VP",
        value: ratioText(range.low.price_to_book),
        note: formatMonthLong(range.low.month),
      },
      {
        label: "Maior P/VP",
        value: ratioText(range.high.price_to_book),
        note: formatMonthLong(range.high.month),
      },
    );
  }
  if (change !== null) {
    stats.push({
      label: "Valor patrimonial em 12 meses",
      value: change,
      note: "Sem contar os rendimentos pagos",
    });
  }
  const latest = scaled(months[months.length - 1].book_value) ?? 0;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-semibold">Mês a mês</h3>
        {range !== null && (
          <Segmented
            label="O que o histórico mostra"
            value={view}
            onChange={setView}
            options={[
              { value: "ratio", label: "P/VP" },
              { value: "values", label: "Preço e patrimônio" },
            ]}
          />
        )}
      </div>
      <StatRow stats={stats} />
      <IndexChart
        key={shown}
        dates={months.map((m) => `${m.month}-01`)}
        labels={months.map((m) => formatMonth(m.month))}
        titles={months.map((m) => formatMonthLong(m.month))}
        series={seriesOf(shown, months)}
        baseline={shown === "ratio" ? SCALE : latest}
        formatTick={(value) =>
          shown === "ratio"
            ? formatPriceToBook(value / SCALE)
            : formatPerUnit((value / SCALE).toFixed(2), "BRL", false)
        }
        ariaLabel={
          shown === "ratio"
            ? "P/VP do fundo no fim de cada mês"
            : "Valor patrimonial e preço da cota em cada mês"
        }
      />
      <p className="text-muted max-w-prose text-xs">
        {shown === "ratio"
          ? "A linha do 1,00 é o preço igual ao patrimônio. "
          : "A linha de referência é o valor patrimonial do último informe. "}
        Meses antes de um desdobramento já estão na cota de hoje. Um P/VP baixo não quer dizer que o
        fundo está barato: pode haver um bom motivo.
      </p>
    </div>
  );
}
