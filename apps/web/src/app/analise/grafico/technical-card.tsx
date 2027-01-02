"use client";

import { useState } from "react";

import { AssetLink } from "@/components/asset-link";
import { Pulse } from "@/components/card";
import { IndexChart, type IndexSeries } from "@/components/charts/index-chart";
import { StatRow } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import { Segmented } from "@/components/segmented";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { Resource } from "@/components/use-resource";
import type { PriceAlert, PriceChart, TechnicalDays } from "@/lib/api";
import {
  formatClose,
  formatCompactMoney,
  formatDate,
  formatMonth,
  toChartNumber,
} from "@/lib/format";
import { pctText } from "@/lib/price-inflation";
import {
  averageLines,
  averageReadings,
  bandLines,
  DOLLAR,
  type Followed,
  periodStats,
  strengthText,
  tickerLabel,
  tradeDots,
  visibleAlerts,
} from "@/lib/technicals";

const PERIODS = [
  { value: "30", label: "1 mês" },
  { value: "90", label: "3 meses" },
  { value: "180", label: "6 meses" },
  { value: "365", label: "12 meses" },
  { value: "1095", label: "3 anos" },
] as const;
const COLORS: Record<string, string> = {
  average_20: "var(--cat-4)",
  average_50: "var(--cat-1)",
  average_200: "var(--cat-6)",
  upper: "var(--muted)",
  lower: "var(--muted)",
};

/** Preço, médias, bandas, IFR e as negociações da pessoa no período. */
export function TechnicalCard({
  asset,
  state,
  reload,
  days,
  onDays,
  alerts,
  hidden,
}: {
  asset: Followed;
  state: Resource<PriceChart | null>;
  reload: () => Promise<void>;
  days: TechnicalDays;
  onDays: (days: TechnicalDays) => void;
  alerts: PriceAlert[];
  hidden: boolean;
}) {
  const chart = state.kind === "ready" ? state.data : null;
  return (
    <section aria-labelledby="preco" className={`${CARD} min-w-0`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="preco" className={CARD_TITLE}>
            {asset.ticker === DOLLAR.ticker ? (
              "Dólar em reais"
            ) : (
              <AssetLink ticker={asset.ticker} />
            )}
          </h2>
          <p className={SUBTITLE}>Preço de fechamento de cada pregão, até ontem.</p>
        </div>
        <Segmented
          label="Período"
          options={PERIODS}
          value={String(days) as (typeof PERIODS)[number]["value"]}
          onChange={(value) => onDays(Number(value) as TechnicalDays)}
        />
      </div>
      {state.kind === "loading" && <Pulse label="Buscando os preços…" className="bg-mist h-80" />}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {chart && chart.points.length < 2 && (
        <p className="text-muted text-sm">
          O Yahoo não tem preços de {tickerLabel(asset.ticker)} neste período, ou não respondeu
          agora.
        </p>
      )}
      {chart && chart.points.length >= 2 && (
        <Technicals chart={chart} alerts={alerts} hidden={hidden} />
      )}
    </section>
  );
}

function Technicals({
  chart,
  alerts,
  hidden,
}: {
  chart: PriceChart;
  alerts: PriceAlert[];
  hidden: boolean;
}) {
  const [bands, setBands] = useState(false);
  const { points, currency } = chart;
  const money = (value: number | null) =>
    value === null ? "—" : formatClose(String(value), currency);
  const line = (
    key: string,
    name: string,
    color: string,
    values: (number | null)[],
    more: Partial<IndexSeries> = {},
  ): IndexSeries => ({ key, name, color, values, texts: values.map(money), ...more });
  const closes = points.map((point) => toChartNumber(point.close));
  const dots = (side: "buy" | "sell", name: string, color: string) => {
    const values = hidden ? [] : tradeDots(chart, side);
    return values.some((value) => value !== null)
      ? [line(side, name, color, values, { dots: true })]
      : [];
  };
  const series = [
    line("close", "Preço", "var(--series-1)", closes, { main: true }),
    ...[...averageLines(chart), ...(bands ? bandLines(chart) : [])].map((l) =>
      line(l.key, l.name, COLORS[l.key], l.values),
    ),
    ...visibleAlerts(chart, alerts).map((alert) =>
      line(
        alert.id,
        "Alerta",
        "var(--cat-2)",
        points.map(() => toChartNumber(alert.price)),
      ),
    ),
    ...dots("buy", "Suas compras", "var(--cat-1)"),
    ...dots("sell", "Suas vendas", "var(--loss)"),
  ];
  const dates = points.map((point) => point.date);
  const short = (day: string) => formatDate(day).slice(0, 5);
  const long = dates.length > 130;
  const axis = {
    dates,
    labels: dates.map((day) => (long ? formatMonth(day.slice(0, 7)) : short(day))),
    titles: dates.map(formatDate),
  };
  const stats = periodStats(chart);
  const last = points[points.length - 1];
  const strength = points.map((point) => (point.rsi === null ? null : toChartNumber(point.rsi)));
  return (
    <>
      <StatRow
        stats={[
          {
            label: "Último fechamento",
            value: formatClose(last.close, currency),
            note: formatDate(last.date),
          },
          { label: "No período", value: pctText(stats.change) },
          {
            label: "Menor e maior",
            value: `${formatClose(stats.low.close, currency)} a ${formatClose(stats.high.close, currency)}`,
            note: `${formatDate(stats.low.date)} e ${formatDate(stats.high.date)}`,
          },
        ]}
      />
      {chart.restarted_on && (
        <p className="text-warn-ink bg-warn-bg rounded-xl px-3 py-2 text-sm">
          Em {formatDate(chart.restarted_on)} o preço mudou 30% ou mais num dia, o que parece
          desdobramento ou grupamento. O gráfico começa ali.
        </p>
      )}
      <IndexChart
        {...axis}
        series={series}
        ariaLabel={`Preço de ${chart.ticker}`}
        heightClass="h-80"
        baseline={closes[0]}
        rangeFloor={closes[0] * 0.02}
        formatTick={(value) =>
          Math.abs(value) >= 1000 ? formatCompactMoney(value, currency) : money(value)
        }
        help={[
          "A linha grossa é o preço de fechamento. A linha reta do fundo é o preço no começo do período.",
          "Cada média é o preço médio dos últimos 20, 50 ou 200 pregões: mostra a direção sem o sobe e desce de cada dia.",
          "As bandas ficam dois desvios acima e abaixo da média de 20: quanto mais largas, mais o preço oscila.",
          "Toque num nome da legenda para esconder a linha.",
        ]}
      />
      <label className="flex min-h-11 items-center gap-2 self-start text-sm">
        <input
          type="checkbox"
          checked={bands}
          onChange={(event) => setBands(event.target.checked)}
          className="accent-brand size-4"
        />
        Mostrar bandas de Bollinger
      </label>
      {last.rsi !== null && (
        <div>
          <h3 className="font-semibold">Força do movimento (IFR)</h3>
          <p className="text-muted mb-2 text-sm">
            {last.rsi.replace(".", ",")} de 100: {strengthText(last.rsi)}. Acima de 70 subiu rápido;
            abaixo de 30, caiu rápido.
          </p>
          <IndexChart
            {...axis}
            series={[
              {
                key: "rsi",
                name: "IFR de 14 pregões",
                color: "var(--cat-6)",
                main: true,
                values: strength,
                texts: points.map((point) => point.rsi?.replace(".", ",") ?? "—"),
              },
            ]}
            ariaLabel={`IFR de ${chart.ticker}`}
            heightClass="h-32"
            baseline={50}
            rangeFloor={40}
            formatTick={(value) => value.toFixed(0)}
            help={[
              "Compara as altas com as quedas dos últimos 14 pregões, de 0 a 100. No 50, os dois lados se igualam.",
            ]}
          />
        </div>
      )}
      <ul className="text-sm">
        {averageReadings(chart).map((text) => (
          <li key={text}>{text}</li>
        ))}
      </ul>
      <p className="text-muted text-xs">
        Estes números descrevem o que o preço já fez; não dizem o que ele vai fazer e não são
        recomendação de compra ou venda. Para negociar, use a sua corretora.
      </p>
    </>
  );
}
