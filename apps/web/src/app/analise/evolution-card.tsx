"use client";

import { useCallback, useState } from "react";

import { ValueChart } from "@/components/charts/value-chart";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { lastMonths } from "@/lib/analysis";
import type { AssetClass } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";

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
}: {
  currency: CurrencyCode;
  assetClass: AssetClass | null;
  hidden: boolean;
  quotes: boolean;
}) {
  const load = useCallback(
    () => api.getValueHistory(currency, assetClass, quotes),
    [currency, assetClass, quotes],
  );
  const { state, reload } = useResource(load);
  const [period, setPeriod] = useState<Period>("12m");
  const months = PERIODS.find((p) => p.value === period)?.months ?? null;
  const points = state.kind === "ready" ? lastMonths(state.data.points, months) : [];
  const withoutPrice = points.some((p) => p.without_price > 0);

  return (
    <section
      aria-labelledby="evolucao-valor"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="evolucao-valor" className="font-display text-lg font-semibold">
            Evolução: valor de mercado × aplicado
          </h2>
          <p className="text-muted text-sm">
            No fim de cada mês e hoje, recalculado dos seus lançamentos com os preços de fechamento
            públicos.
          </p>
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
      {state.kind === "loading" && <div className="bg-mist h-56 animate-pulse rounded-xl" />}
      {state.kind === "error" && (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      )}
      {state.kind === "ready" && points.length === 0 && (
        <p className="text-muted text-sm">Nada no período.</p>
      )}
      {state.kind === "ready" && points.length > 0 && (
        <ValueChart
          ariaLabel={`Valor de mercado e valor aplicado, em ${currency === "BRL" ? "reais" : "dólares"}`}
          formatTick={(value) => formatCompactMoney(value, currency, hidden)}
          extraName="Proventos acumulados"
          points={points.map((point, index) => {
            const today = index === points.length - 1;
            const month = point.date.slice(0, 7);
            return {
              key: point.date,
              label: formatMonth(month),
              title: today ? `Hoje, ${formatDate(point.date)}` : formatMonthLong(month),
              market: toChartNumber(point.market_value),
              invested: toChartNumber(point.invested),
              marketText: formatMoney(point.market_value, currency, hidden),
              investedText: formatMoney(point.invested, currency, hidden),
              extraText: formatMoney(point.income, currency, hidden),
            };
          })}
        />
      )}
      {state.kind === "ready" && (!quotes || withoutPrice) && points.length > 0 && (
        <p className="text-muted text-xs">
          {quotes
            ? "Alguns meses têm ativos sem preço de fechamento; eles entram pelo custo."
            : "Sem as cotações ligadas, a evolução mostra o custo: ligue-as para ver o valor de mercado."}
        </p>
      )}
    </section>
  );
}
