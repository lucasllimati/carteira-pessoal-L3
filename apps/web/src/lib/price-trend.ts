/**
 * Gráfico pequeno do preço (30 dias, 90 dias ou 12 meses) e a variação por período. Os
 * números vêm da API (`GET /portfolio/price-trends`); `number` só para desenhar a linha.
 */
import type { PriceWindowGap } from "./api";
import { toChartNumber } from "./format";

export const TREND_PERIODS = [
  { days: 30, label: "30 dias" },
  { days: 90, label: "90 dias" },
  { days: 365, label: "12 meses" },
] as const;
export type TrendDays = (typeof TREND_PERIODS)[number]["days"];
export const DEFAULT_TREND: TrendDays = 30;

export const periodLabel = (days: number): string => (days === 365 ? "12 meses" : `${days} dias`);

/** Por que o período não tem número, em palavras da pessoa. */
export function trendGapText(reason: PriceWindowGap): string {
  switch (reason) {
    case "no_data":
      return "sem preço recente";
    case "short_history":
      return "histórico mais curto";
    case "few_sessions":
      return "poucos fechamentos";
    case "possible_split":
      return "possível desdobramento no período";
  }
}

/** Os pontos da linha ("x,y x,y…") numa caixa `width` × `height`; `null` com menos de dois. */
export function sparkPoints(
  points: readonly { close: string }[],
  width: number,
  height: number,
): string | null {
  if (points.length < 2) return null;
  const values = points.map((point) => toChartNumber(point.close));
  const low = Math.min(...values);
  const range = Math.max(...values) - low;
  const pad = 2; // a linha tem 2px: sem folga, o pico sairia cortado
  return values
    .map((value, index) => {
      const x = pad + (index / (values.length - 1)) * (width - 2 * pad);
      const y = range === 0 ? height / 2 : pad + (1 - (value - low) / range) * (height - 2 * pad);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}
