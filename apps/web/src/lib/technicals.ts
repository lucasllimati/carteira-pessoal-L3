/** Listas, linhas e leituras da tela Gráfico. Descreve o preço; não recomenda nada. */
import type { AlertDirection, Position, PriceAlert, PriceChart, WatchItem } from "./api";
import { type CurrencyCode, formatClose, toChartNumber } from "./format";

export type Followed = {
  ticker: string;
  currency: CurrencyCode;
  price: string | null;
  dayChange: string | null;
  owned: boolean;
  crypto?: boolean;
};

/** O dólar em reais: está sempre na tela, sem fazer parte da carteira. */
export const DOLLAR: Followed = {
  ticker: "BRL=X",
  currency: "BRL",
  price: null,
  dayChange: null,
  owned: false,
};
export const tickerLabel = (ticker: string) => (ticker === DOLLAR.ticker ? "Dólar" : ticker);

/** Os ativos da carteira e, depois, os só acompanhados; cada grupo por código. */
export function followedAssets(positions: Position[], watch: WatchItem[]): Followed[] {
  const key = (item: { ticker: string; currency: string }) => `${item.ticker} ${item.currency}`;
  const owned = new Set(positions.map(key));
  const entry = (item: Position | WatchItem, isOwned: boolean): Followed => ({
    ticker: item.ticker,
    currency: item.currency,
    price: item.market_price,
    dayChange: item.day_change_pct,
    owned: isOwned,
    crypto: item.asset_class === "cripto",
  });
  const sort = (list: Followed[]) => list.sort((a, b) => a.ticker.localeCompare(b.ticker));
  return [
    ...sort(positions.map((item) => entry(item, true))),
    ...sort(watch.filter((item) => !owned.has(key(item))).map((item) => entry(item, false))),
  ];
}

export type ChartLine = { key: string; name: string; values: (number | null)[] };

const num = (value: string | null) => (value === null ? null : toChartNumber(value));

/** As médias que têm algum valor no período. */
export function averageLines(chart: PriceChart): ChartLine[] {
  return ([20, 50, 200] as const)
    .map((size) => ({
      key: `average_${size}`,
      name: `Média de ${size}`,
      values: chart.points.map((point) => num(point[`average_${size}`])),
    }))
    .filter((line) => line.values.some((value) => value !== null));
}

export function bandLines(chart: PriceChart): ChartLine[] {
  return [
    { key: "upper", name: "Banda de cima", values: chart.points.map((p) => num(p.upper)) },
    { key: "lower", name: "Banda de baixo", values: chart.points.map((p) => num(p.lower)) },
  ].filter((line) => line.values.some((value) => value !== null));
}

/**
 * As compras ou as vendas como pontos no gráfico, cada uma no primeiro pregão desenhado a partir
 * do dia dela (o período longo não desenha todos). Duas no mesmo ponto: fica a mais nova.
 */
export function tradeDots(chart: PriceChart, side: "buy" | "sell"): (number | null)[] {
  const values: (number | null)[] = chart.points.map(() => null);
  for (const trade of chart.trades) {
    if (trade.side !== side) continue;
    const index = chart.points.findIndex((point) => point.date >= trade.date);
    if (index >= 0) values[index] = toChartNumber(trade.price);
  }
  return values;
}

/** Alertas perto do que o gráfico mostra: um preço distante achataria a linha. */
export function visibleAlerts(chart: PriceChart, alerts: PriceAlert[]): PriceAlert[] {
  const closes = chart.points.map((point) => toChartNumber(point.close));
  const [low, high] = [Math.min(...closes), Math.max(...closes)];
  return alerts.filter((alert) => {
    const price = toChartNumber(alert.price);
    return (
      alert.ticker === chart.ticker &&
      alert.currency === chart.currency &&
      price >= low * 0.85 &&
      price <= high * 1.15
    );
  });
}

const PCT = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });

/** "4,2% acima da média de 200 pregões (R$ 30,10)", do último ponto. */
export function averageReadings(chart: PriceChart): string[] {
  const last = chart.points.at(-1);
  if (!last) return [];
  const close = toChartNumber(last.close);
  return ([20, 50, 200] as const).flatMap((size) => {
    const average = last[`average_${size}`];
    if (average === null) return [];
    const gap = (close / toChartNumber(average) - 1) * 100;
    const where =
      Math.abs(gap) < 0.05
        ? "Na"
        : `${PCT.format(Math.abs(gap))}% ${gap > 0 ? "acima" : "abaixo"} da`;
    return [`${where} média de ${size} pregões (${formatClose(average, chart.currency)})`];
  });
}

/** O que o IFR quer dizer, em palavras. */
export function strengthText(rsi: string | null): string {
  if (rsi === null) return "faltam pregões para calcular";
  const value = toChartNumber(rsi);
  if (value >= 70) return "subiu rápido nos últimos pregões";
  if (value <= 30) return "caiu rápido nos últimos pregões";
  return "sem exagero para nenhum lado";
}

/** Quanto o preço mudou do primeiro ao último ponto, e os extremos. */
export function periodStats(chart: PriceChart) {
  const closes = chart.points.map((point) => toChartNumber(point.close));
  const first = closes[0];
  const last = closes[closes.length - 1];
  const at = (value: number) => chart.points[closes.indexOf(value)];
  return {
    change: ((last / first - 1) * 100).toFixed(2),
    low: at(Math.min(...closes)),
    high: at(Math.max(...closes)),
  };
}

/** Um preço acima do de agora espera subir; abaixo, cair. */
export function likelyDirection(price: number, now: number): AlertDirection {
  return price >= now ? "up" : "down";
}

export function alertText(alert: PriceAlert): string {
  return `${alert.direction === "up" ? "subir" : "cair"} até ${formatClose(alert.price, alert.currency)}`;
}
