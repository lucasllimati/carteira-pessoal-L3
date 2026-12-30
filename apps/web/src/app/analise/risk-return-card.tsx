"use client";

import { useCallback, useState } from "react";

import { ScatterChart } from "@/components/charts/scatter-chart";
import { StatRow } from "@/components/charts/stat-row";
import { SignedPercent } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { ShowMore } from "@/components/show-more";
import { SortHead } from "@/components/sort-head";
import { CARD } from "@/components/ui";
import { useScopedResource } from "@/components/use-scoped-resource";
import * as api from "@/lib/api";
import type { CustomClass, Position } from "@/lib/api";
import { classColor, classNameOf } from "@/lib/class-key";
import {
  type CurrencyCode,
  formatMoney,
  formatPercent,
  formatShare,
  toChartNumber,
} from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import { periodStart } from "@/lib/returns";
import { type RiskReturn, riskReturn, yearlySpread } from "@/lib/risk-return";
import { orderRows, type SortState } from "@/lib/table-sort";
import { whenFree } from "@/lib/when-free";

const FIRST = 8;
const PCT = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });

/**
 * Risco e retorno (aba Risco): cada ativo pela oscilação do preço (para a direita, balança mais)
 * e pela variação em 12 meses (para cima, subiu mais), do tamanho do que vale. A oscilação da
 * bolsa inteira fica ao lado da do Ibovespa, nos mesmos dias. Precisa das cotações.
 */
export function RiskReturnCard({
  positions,
  custom,
  currency,
  combined,
}: {
  /** Os ativos da tela, já na moeda dos totais. */
  positions: Position[];
  custom?: CustomClass[];
  currency: CurrencyCode;
  combined: boolean;
}) {
  const { quotes, hidden } = usePortfolio();
  const load = useCallback(async () => {
    if (!quotes) return null;
    const trends: api.AssetPriceTrend[] = [];
    for (const each of combined ? (["BRL", "USD"] as const) : [currency]) {
      trends.push(...(await whenFree(() => api.getPriceTrends(each, 365))).items);
    }
    const since = periodStart("12m", todayIso());
    const returns = await whenFree(() => api.getReturns(currency, true, since, combined));
    return { trends, points: returns.points };
  }, [quotes, combined, currency]);
  const { state, reload } = useScopedResource(load, `${currency} ${combined} ${quotes}`);
  return (
    <section aria-labelledby="risco-retorno" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="risco-retorno" className="font-display text-lg font-semibold">
          Risco e retorno
        </h2>
        <p className="text-muted text-sm">
          Quanto o preço de cada ativo balança e quanto variou em 12 meses. Quem balança mais que o
          Ibovespa pede mais sangue-frio.
        </p>
      </div>
      {!quotes ? (
        <p className="text-muted text-sm">Ligue as cotações para ver o risco de cada ativo.</p>
      ) : state.kind === "error" ? (
        <LoadError message={state.message} onRetry={reload} />
      ) : state.kind !== "ready" || state.data === null ? (
        <div role="status" className="bg-mist h-72 animate-pulse rounded-xl">
          <span className="sr-only">Calculando o risco de cada ativo…</span>
        </div>
      ) : (
        <RiskReturnBody
          rows={riskReturn(positions, state.data.trends)}
          held={positions.length}
          mine={yearlySpread(state.data.points.map((p) => p.portfolio))}
          market={yearlySpread(state.data.points.map((p) => p.ibovespa))}
          custom={custom}
          currency={currency}
          hidden={hidden}
        />
      )}
    </section>
  );
}

type Column = "ticker" | "volatility" | "change" | "value";

export function RiskReturnBody({
  rows,
  held,
  mine,
  market,
  custom,
  currency,
  hidden,
}: {
  rows: RiskReturn[];
  held: number;
  mine: number | null;
  market: number | null;
  custom?: CustomClass[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const [sort, setSort] = useState<SortState<Column>>({ key: "volatility", down: true });
  const [all, setAll] = useState(false);
  const share = (value: number | null) =>
    value === null ? "—" : formatShare(value.toFixed(1), hidden);
  const ordered = orderRows(
    rows,
    (row) =>
      hidden || sort.key === "ticker"
        ? row.position.ticker
        : sort.key === "value"
          ? toChartNumber(row.value)
          : row[sort.key],
    hidden ? false : sort.down,
  );
  const shown = all ? ordered : ordered.slice(0, FIRST);
  const missing = held - rows.length;
  const calmer =
    mine === null || market === null || market === 0
      ? null
      : mine <= market
        ? "menos que o Ibovespa"
        : "mais que o Ibovespa";
  const head = { sort, onSort: setSort };
  return (
    <>
      <StatRow
        stats={[
          {
            label: "A sua bolsa oscila",
            value: share(mine),
            note: hidden || !calmer ? "em um ano" : `em um ano, ${calmer}`,
          },
          { label: "O Ibovespa oscila", value: share(market), note: "nos mesmos dias" },
        ]}
      />
      {rows.length === 0 ? (
        <p className="text-muted text-sm">
          Ainda sem histórico de preço para medir. São precisos 60 pregões.
        </p>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          {hidden ? (
            <p className="bg-mist text-muted rounded-xl p-4 text-sm">
              Gráfico escondido junto com os valores. Toque no olho no topo (&quot;Mostrar
              valores&quot;) para ver.
            </p>
          ) : (
            <ScatterChart
              ariaLabel="Oscilação e variação em 12 meses de cada ativo"
              xName="Oscilação em um ano"
              yName="Variação do preço em 12 meses"
              formatTick={(value) => `${PCT.format(value)}%`}
              reference={market === null ? null : { x: market, label: "Ibovespa" }}
              help={[
                "Cada bolinha é um ativo; o tamanho é quanto você tem nele, e a cor é o tipo.",
                "Mais à direita, o preço balança mais. Mais acima, subiu mais em 12 meses.",
                "Os nomes aparecem nas maiores; toque nas outras para ver.",
              ]}
              points={rows.map((row) => ({
                key: `${row.position.ticker}-${row.position.currency}`,
                label: row.position.ticker,
                x: row.volatility,
                y: row.change,
                size: toChartNumber(row.value),
                color: classColor(row.position, custom),
                rows: [
                  { name: "Oscilação", value: share(row.volatility) },
                  { name: "12 meses", value: formatPercent(row.change.toFixed(1), false) },
                  { name: "Você tem", value: formatMoney(row.value, currency, false) },
                  { name: "Tipo", value: classNameOf(row.position) },
                ],
              }))}
            />
          )}
          <div className="min-w-0">
            <table className="w-full text-sm tabular-nums">
              <caption className="sr-only">Oscilação e variação de cada ativo</caption>
              <thead className="text-muted text-xs">
                <tr className="text-right">
                  <SortHead column="ticker" label="Ativo" text className="text-left" {...head} />
                  <SortHead column="volatility" label="Oscila" className="text-right" {...head} />
                  <SortHead column="change" label="12 meses" className="text-right" {...head} />
                  <SortHead column="value" label="Você tem" className="text-right" {...head} />
                </tr>
              </thead>
              <tbody>
                {shown.map((row) => (
                  <tr
                    key={`${row.position.ticker}-${row.position.currency}`}
                    className="border-line border-t"
                  >
                    <th scope="row" className="py-2 text-left font-semibold">
                      {row.position.ticker}
                    </th>
                    <td className="py-2 pl-2 text-right">{share(row.volatility)}</td>
                    <td className="py-2 pl-2 text-right">
                      <SignedPercent value={row.change.toFixed(1)} hidden={hidden} />
                    </td>
                    <td className="py-2 pl-2 text-right">
                      {formatMoney(row.value, currency, hidden)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {ordered.length > shown.length && (
              <ShowMore remaining={ordered.length - shown.length} onClick={() => setAll(true)} />
            )}
          </div>
        </div>
      )}
      <p className="text-muted text-xs">
        A oscilação é o desvio-padrão da variação de cada pregão, levado a um ano. A variação é só
        do preço, sem os proventos, na moeda do ativo.
        {missing > 0 &&
          ` ${count(missing, "ativo ficou", "ativos ficaram")} de fora: pouco histórico, sem preço ou com possível desdobramento.`}
      </p>
    </>
  );
}
