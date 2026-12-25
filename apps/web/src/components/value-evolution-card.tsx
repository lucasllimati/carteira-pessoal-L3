"use client";

import { useCallback, useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { ValueChart } from "@/components/charts/value-chart";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import { IncomeSnowball } from "@/components/income-snowball";
import { YearByYearTable } from "@/components/year-by-year-table";
import * as api from "@/lib/api";
import { lastMonths, monthEnds } from "@/lib/analysis";
import type { AssetClass } from "@/lib/api";
import { gainStats, periodChange } from "@/lib/chart-stats";
import type { CurrencyCode } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { yearByYear } from "@/lib/year-by-year";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPercent,
  formatQuantity,
  isNegative,
  toChartNumber,
} from "@/lib/format";
import { Pulse } from "@/components/card";
import { CARD } from "./ui";

type View = "value" | "gain";
const VIEWS: { value: View; label: string }[] = [
  { value: "value", label: "Aplicado × mercado" },
  { value: "gain", label: "Ganho de capital" },
];

type Period = "12m" | "5y" | "all";
const PERIODS: { value: Period; label: string; months: number | null }[] = [
  { value: "12m", label: "12 meses", months: 12 },
  { value: "5y", label: "5 anos", months: 60 },
  { value: "all", label: "Tudo", months: null },
];

export function EvolutionCard({
  currency,
  assetClass,
  hidden,
  quotes,
  yearTable = false,
  ticker,
}: {
  currency: CurrencyCode;
  assetClass: AssetClass | null;
  hidden: boolean;
  quotes: boolean;
  /** Mostra a tabela "Ano a ano" (na Análise; a Visão geral fica só com o gráfico). */
  yearTable?: boolean;
  /** Só um ativo (a tela do ativo). */
  ticker?: string;
}) {
  const load = useCallback(
    () => api.getValueHistory(currency, assetClass, quotes, ticker),
    [currency, assetClass, quotes, ticker],
  );
  const { state, reload } = useResource(load);
  const [period, setPeriod] = useState<Period>("12m");
  const [view, setView] = useState<View>("value");
  const months = PERIODS.find((p) => p.value === period)?.months ?? null;
  const points = state.kind === "ready" ? lastMonths(state.data.points, months) : [];
  const withoutPrice = points.some((p) => p.without_price > 0);
  const last = points.at(-1);
  const change = periodChange(points);
  // Oculto, o ganho não diz nem em que mês subiu ou caiu.
  const swings = hidden ? null : gainStats(monthEnds(points));

  return (
    <section aria-labelledby="evolucao-valor" className={`${CARD} min-w-0`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="evolucao-valor" className="font-display text-lg font-semibold">
            {view === "value"
              ? "Evolução: valor de mercado × aplicado"
              : "Ganho de capital no fim de cada mês"}
          </h2>
          <p className="text-muted text-sm">
            {ticker
              ? `Só ${ticker}, recalculado dos seus lançamentos com os preços de fechamento públicos (a cada pregão; antes de 5 anos, uma vez por semana).`
              : view === "value"
                ? "Só o que está na bolsa (ações, FIIs, ETFs e BDRs), sem renda fixa e investimentos pelo valor. A cada pregão (antes de 5 anos, uma vez por semana) e hoje, recalculado dos seus lançamentos com os preços de fechamento públicos."
                : "Só o que está na bolsa (ações, FIIs, ETFs e BDRs). No fim de cada mês e hoje, recalculado dos seus lançamentos com os preços de fechamento públicos."}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <div
            role="group"
            aria-label="Visão"
            className="bg-mist inline-flex rounded-full p-1 text-sm"
          >
            {VIEWS.map((option) => (
              <button
                key={option.value}
                type="button"
                aria-pressed={option.value === view}
                onClick={() => setView(option.value)}
                className={`focus-visible:outline-brand rounded-full px-3 py-1 focus-visible:outline-2 ${
                  option.value === view
                    ? "bg-accent text-on-accent font-semibold"
                    : "text-muted hover:text-ink"
                }`}
              >
                {option.label}
              </button>
            ))}
          </div>
          <div
            role="group"
            aria-label="Período"
            className="bg-mist inline-flex rounded-full p-1 text-sm"
          >
            {PERIODS.map((option) => (
              <button
                key={option.value}
                type="button"
                aria-pressed={option.value === period}
                onClick={() => setPeriod(option.value)}
                className={`focus-visible:outline-brand rounded-full px-3 py-1 focus-visible:outline-2 ${
                  option.value === period
                    ? "bg-accent text-on-accent font-semibold"
                    : "text-muted hover:text-ink"
                }`}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
      </div>
      {state.kind === "loading" && (
        <Pulse label="Carregando a evolução…" className="bg-mist h-56 rounded-xl" />
      )}
      {state.kind === "error" && (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      )}
      {state.kind === "ready" && points.length === 0 && (
        <p className="text-muted text-sm">Nada no período.</p>
      )}
      {state.kind === "ready" && view === "gain" && last && !quotes && (
        <p className="bg-mist rounded-xl p-4 text-sm">
          O ganho de capital compara o valor de mercado com o aplicado, então precisa das cotações.
          Ligue as cotações para ver quanto ganharia ou perderia se vendesse.
        </p>
      )}
      {state.kind === "ready" && view === "gain" && last && quotes && (
        <>
          <p className="text-sm">
            Se vendesse tudo hoje:{" "}
            <SignedMoney amount={last.gain} currency={currency} hidden={hidden} />
            {last.gain_pct !== null && (
              <span className="text-muted">
                {" "}
                ({formatPercent(last.gain_pct, hidden)} do aplicado)
              </span>
            )}
            . Ganho de capital = valor de mercado menos o aplicado, antes de imposto e custos de
            venda.
            {last.without_price > 0 &&
              ` ${last.without_price === 1 ? "Um ativo está" : `${last.without_price} ativos estão`} sem preço hoje e ${last.without_price === 1 ? "entra" : "entram"} pelo custo, sem ganho nem perda.`}
          </p>
          {swings && (
            <StatRow
              stats={[
                {
                  label: "Mês em que o ganho mais subiu",
                  value: (
                    <SignedMoney amount={swings.best.amount} currency={currency} hidden={false} />
                  ),
                  note: formatMonthLong(swings.best.key),
                },
                {
                  label: "Mês em que o ganho mais caiu",
                  value: (
                    <SignedMoney amount={swings.worst.amount} currency={currency} hidden={false} />
                  ),
                  note: formatMonthLong(swings.worst.key),
                },
              ]}
            />
          )}
          <ColumnChart
            hidden={hidden}
            ariaLabel={`Ganho de capital no fim de cada mês, em ${currency === "BRL" ? "reais" : "dólares"}`}
            diverging
            series={
              hidden
                ? [{ name: "Ganho ou perda", colorClass: "bg-series-1" }]
                : [
                    { name: "Ganho", colorClass: "bg-gain" },
                    { name: "Perda", colorClass: "bg-loss" },
                  ]
            }
            formatTick={(value) => formatCompactMoney(value, currency, hidden)}
            columns={monthEnds(points).map((point, index, ends) => {
              const today = index === ends.length - 1;
              const month = point.date.slice(0, 7);
              const base = {
                key: point.date,
                label: formatMonth(month),
                title: today ? `Hoje, ${formatDate(point.date)}` : formatMonthLong(month),
              };
              const amount = Math.abs(toChartNumber(point.gain));
              if (hidden) {
                return {
                  ...base,
                  values: [amount],
                  texts: [formatMoney(point.gain, currency, true)],
                };
              }
              const negative = isNegative(point.gain);
              const text = `${formatMoney(point.gain, currency)}${point.gain_pct !== null ? ` (${formatPercent(point.gain_pct)})` : ""}`;
              return {
                ...base,
                values: [negative ? 0 : amount, negative ? amount : 0],
                texts: [negative ? "—" : text, negative ? text : "—"],
              };
            })}
          />
        </>
      )}
      {state.kind === "ready" && last && view === "value" && change && (
        <StatRow
          stats={[
            {
              label: quotes ? "Valor de mercado" : "Custo hoje",
              value: formatMoney(last.market_value, currency, hidden),
              note: `aplicado: ${formatMoney(last.invested, currency, hidden)}`,
            },
            {
              label: "Dinheiro novo no período",
              value: formatMoney(change.contributed, currency, hidden),
              note: `compras − vendas, desde ${formatDate(change.since)}`,
            },
            ...(quotes
              ? [
                  {
                    label: "Ganho de capital no período",
                    value: <SignedMoney amount={change.gain} currency={currency} hidden={hidden} />,
                    note: "quanto o ganho no papel mudou",
                  },
                ]
              : []),
            {
              label: "Proventos no período",
              value: formatMoney(change.income, currency, hidden),
              note: `desde ${formatDate(change.since)}`,
            },
          ]}
        />
      )}
      {state.kind === "ready" && last && view === "value" && (
        <ValueChart
          ariaLabel={`Valor de mercado e valor aplicado, em ${currency === "BRL" ? "reais" : "dólares"}`}
          formatTick={(value) => formatCompactMoney(value, currency, hidden)}
          extraName="Proventos acumulados"
          quantityName={ticker ? "Quantidade" : undefined}
          points={points.map((point, index) => {
            const today = index === points.length - 1;
            const month = point.date.slice(0, 7);
            return {
              key: point.date,
              label: formatMonth(month),
              title: today ? `Hoje, ${formatDate(point.date)}` : formatDate(point.date),
              market: toChartNumber(point.market_value),
              invested: toChartNumber(point.invested),
              marketText: formatMoney(point.market_value, currency, hidden),
              investedText: formatMoney(point.invested, currency, hidden),
              extraText: formatMoney(point.income, currency, hidden),
              quantityText:
                ticker && point.quantity != null
                  ? formatQuantity(point.quantity, hidden)
                  : undefined,
            };
          })}
        />
      )}
      {state.kind === "ready" && view === "value" && (!quotes || withoutPrice) && last && (
        <p className="text-muted text-xs">
          {quotes
            ? "Alguns dias têm ativos sem preço de fechamento; nesses dias eles entram pelo custo."
            : "Sem as cotações ligadas, a evolução mostra o custo: ligue-as para ver o valor de mercado."}
        </p>
      )}
      {/* Todos os anos da série, qualquer que seja o período do gráfico; precisa do valor de mercado. */}
      {yearTable && state.kind === "ready" && view === "value" && quotes && (
        <YearByYearTable
          rows={yearByYear(state.data.points, todayIso())}
          currency={currency}
          hidden={hidden}
          reportLink={currency === "BRL" && assetClass === null}
        />
      )}
      {/* Compras, vendas e proventos não dependem das cotações. */}
      {yearTable && state.kind === "ready" && view === "value" && (
        <IncomeSnowball
          rows={yearByYear(state.data.points, todayIso())}
          currency={currency}
          hidden={hidden}
        />
      )}
    </section>
  );
}
