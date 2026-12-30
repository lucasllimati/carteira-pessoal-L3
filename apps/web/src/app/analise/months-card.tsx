"use client";

import { useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { SignedMoney, SignedPercent } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { Segmented } from "@/components/segmented";
import { ShowMore } from "@/components/show-more";
import { SortHead } from "@/components/sort-head";
import { CARD } from "@/components/ui";
import type { Resource } from "@/components/use-resource";
import type { MonthlyGains } from "@/lib/api";
import type { ClassKey } from "@/lib/class-key";
import { subtractMoney } from "@/lib/decimal";
import {
  type CurrencyCode,
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { type GainRow, gainRows, monthsOf, monthStats, monthTotals } from "@/lib/monthly-gains";
import { count } from "@/lib/plural";
import { orderRows, type SortState } from "@/lib/table-sort";

const ALL = "tudo";
const FIRST = 10;

/** O ganho de cada mês, já na moeda da tela; `null` sem as cotações. */
export type MonthsResource = { state: Resource<MonthlyGains | null>; reload: () => Promise<void> };

/**
 * "Mês a mês" (aba Desempenho): o ganho de cada mês (preço e vendas, mais proventos), o melhor,
 * o pior e quantos foram positivos; embaixo, o resumo do mês escolhido por tipo ou por ativo.
 */
export function MonthsCard({
  months,
  assetClass,
  currency,
  hidden,
  quotes,
}: {
  months: MonthsResource;
  assetClass: ClassKey | null;
  currency: CurrencyCode;
  hidden: boolean;
  quotes: boolean;
}) {
  const { state, reload } = months;
  return (
    <section aria-labelledby="mes-a-mes" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="mes-a-mes" className="font-display text-lg font-semibold">
          Mês a mês
        </h2>
        <p className="text-muted text-sm">
          Quanto a bolsa ganhou ou perdeu em cada um dos últimos 12 meses. Aporte e venda não contam
          como ganho.
        </p>
      </div>
      {!quotes ? (
        <p className="bg-mist rounded-xl p-4 text-sm">
          Ligue as cotações para ver o ganho de cada mês.
        </p>
      ) : state.kind === "error" ? (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      ) : state.kind !== "ready" || state.data === null ? (
        <div role="status" className="bg-mist h-72 animate-pulse rounded-xl">
          <span className="sr-only">Calculando o ganho de cada mês…</span>
        </div>
      ) : (
        <MonthsBody
          months={monthsOf(state.data.months, assetClass)}
          currency={currency}
          hidden={hidden}
        />
      )}
    </section>
  );
}

export function MonthsBody({
  months,
  currency,
  hidden,
}: {
  months: MonthlyGains["months"];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const totals = monthTotals(months);
  const stats = monthStats(totals);
  if (!stats) return <p className="text-muted text-sm">Ainda sem mês para mostrar.</p>;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const signed = (amount: string) => (
    <SignedMoney
      amount={amount}
      currency={currency}
      hidden={hidden}
      gainLabel="ganho"
      lossLabel="perda"
    />
  );
  return (
    <>
      <StatRow
        stats={[
          {
            label: "Melhor mês",
            value: signed(stats.best.gain),
            note: hidden ? undefined : formatMonthLong(stats.best.month),
          },
          {
            label: "Pior mês",
            value: signed(stats.worst.gain),
            note: hidden ? undefined : formatMonthLong(stats.worst.month),
          },
          { label: "Meses positivos", value: hidden ? "•••" : stats.positive },
          { label: "Meses negativos", value: hidden ? "•••" : stats.negative },
          { label: "Meses sem mudança", value: hidden ? "•••" : stats.neutral },
        ]}
      />
      <ColumnChart
        signed
        hidden={hidden}
        ariaLabel="Ganho de cada mês"
        series={[
          { name: "Preço e vendas", colorClass: "bg-series-1" },
          { name: "Proventos", colorClass: "bg-series-2" },
          { name: "Ganho do mês", colorClass: "bg-ink", kind: "mark" },
        ]}
        markers={totals.map((m) => toChartNumber(m.gain))}
        formatTick={(value) => formatCompactMoney(value, currency, hidden)}
        footer={{ total: [0, 1, 2], mean: [0, 1, 2] }}
        columns={totals.map((m) => {
          const price = subtractMoney(m.gain, m.income);
          return {
            key: m.month,
            label: formatMonth(m.month),
            title: formatMonthLong(m.month),
            values: [toChartNumber(price), toChartNumber(m.income)],
            texts: [money(price), money(m.income), money(m.gain)],
          };
        })}
      />
      <MonthSummary months={months} currency={currency} hidden={hidden} />
    </>
  );
}

type Column = "name" | "start" | "moneyIn" | "income" | "gain" | "pct" | "end";

/** O resumo do mês (ou dos 12) de cada tipo ou ativo: começo, dinheiro novo, proventos e ganho. */
function MonthSummary({
  months,
  currency,
  hidden,
}: {
  months: MonthlyGains["months"];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const [month, setMonth] = useState<string>(months.at(-1)?.month ?? ALL);
  const [by, setBy] = useState<"class" | "asset">("asset");
  const [sort, setSort] = useState<SortState<Column>>({ key: "gain", down: true });
  const [all, setAll] = useState(false);
  const known = month === ALL || months.some((m) => m.month === month);
  const chosen = known ? month : ALL;
  const rows = gainRows(chosen === ALL ? months : months.filter((m) => m.month === chosen), by);
  const valueOf = (row: GainRow) => {
    // Com valores ocultos, a ordem pelo ganho diria quem puxou.
    if (sort.key === "name" || hidden) return row.name;
    const value = row[sort.key];
    return value === null ? null : toChartNumber(value);
  };
  const ordered = orderRows(rows, valueOf, hidden ? false : sort.down);
  const shown = all ? ordered : ordered.slice(0, FIRST);
  const money = (value: string) => formatMoney(value, currency, hidden);
  const head = { sort, onSort: setSort };
  const WIDE = "hidden text-right sm:table-cell";
  return (
    <div className="border-line flex flex-col gap-3 border-t pt-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-semibold">Resumo do mês</h3>
        <div className="flex flex-wrap items-center gap-2">
          <Segmented
            label="Ver o resumo por"
            value={by}
            onChange={setBy}
            options={[
              { value: "asset", label: "Por ativo" },
              { value: "class", label: "Por tipo" },
            ]}
          />
          <select
            aria-label="Mês do resumo"
            value={chosen}
            onChange={(event) => setMonth(event.target.value)}
            className="border-line bg-surface focus-visible:outline-brand rounded-full border px-3 py-2 text-sm focus-visible:outline-2"
          >
            {months.toReversed().map((m, index) => (
              <option key={m.month} value={m.month}>
                {index === 0 ? `${formatMonthLong(m.month)} (até hoje)` : formatMonthLong(m.month)}
              </option>
            ))}
            <option value={ALL}>{`Os ${count(months.length, "mês", "meses")} juntos`}</option>
          </select>
        </div>
      </div>
      {rows.length === 0 ? (
        <p className="text-muted text-sm">Nenhum ativo da bolsa nesse mês.</p>
      ) : (
        <table className="w-full text-sm tabular-nums">
          <caption className="sr-only">Resumo por {by === "asset" ? "ativo" : "tipo"}</caption>
          <thead className="text-muted text-xs">
            <tr className="text-right">
              <SortHead
                column="name"
                label={by === "asset" ? "Ativo" : "Tipo"}
                text
                className="text-left"
                {...head}
              />
              <SortHead column="start" label="No começo" className={WIDE} {...head} />
              <SortHead column="moneyIn" label="Entrou ou saiu" className={WIDE} {...head} />
              <SortHead column="income" label="Proventos" className={WIDE} {...head} />
              <SortHead column="end" label="No fim" className={WIDE} {...head} />
              <SortHead column="gain" label="Ganho" className="text-right" {...head} />
              <SortHead column="pct" label="%" className="text-right" {...head} />
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => (
              <tr key={row.key} className="border-line border-t align-top">
                <th scope="row" className="py-2 pr-2 text-left font-semibold">
                  {row.name}
                  {row.group && (
                    <span className="text-muted block text-xs font-normal">{row.group}</span>
                  )}
                  <span className="text-muted block text-xs font-normal sm:hidden">
                    {money(row.start)} → {money(row.end)}
                    <br />
                    Entrou {money(row.moneyIn)}, proventos {money(row.income)}
                  </span>
                </th>
                <td className={`py-2 pl-2 ${WIDE}`}>{money(row.start)}</td>
                <td className={`py-2 pl-2 ${WIDE}`}>{money(row.moneyIn)}</td>
                <td className={`py-2 pl-2 ${WIDE}`}>{money(row.income)}</td>
                <td className={`py-2 pl-2 ${WIDE}`}>{money(row.end)}</td>
                <td className="py-2 pl-2 text-right">
                  <SignedMoney
                    amount={row.gain}
                    currency={currency}
                    hidden={hidden}
                    gainLabel="ganho"
                    lossLabel="perda"
                  />
                </td>
                <td className="py-2 pl-2 text-right">
                  {row.pct === null ? "—" : <SignedPercent value={row.pct} hidden={hidden} />}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {ordered.length > shown.length && (
        <ShowMore remaining={ordered.length - shown.length} onClick={() => setAll(true)} />
      )}
      <p className="text-muted text-xs">
        O ganho é o valor no fim, menos o do começo, menos o que entrou, mais os proventos. O % é
        sobre o valor do começo somado ao que entrou.
      </p>
    </div>
  );
}
