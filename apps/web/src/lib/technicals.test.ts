import { describe, expect, it } from "vitest";

import type { Position, PriceAlert, PriceChart, WatchItem } from "./api";
import {
  alertText,
  averageLines,
  averageReadings,
  bandLines,
  followedAssets,
  periodStats,
  strengthText,
  tradeDots,
  visibleAlerts,
} from "./technicals";

const point = (date: string, close: string, average: string | null = null) => ({
  date,
  close,
  average_20: average,
  average_50: null,
  average_200: null,
  lower: null,
  upper: null,
  rsi: null,
});
const CHART: PriceChart = {
  ticker: "PETR4",
  currency: "BRL",
  restarted_on: null,
  points: [
    point("2026-12-01", "30.00"),
    point("2026-12-04", "28.00", "29.00"),
    point("2026-12-09", "33.00", "30.00"),
  ],
  trades: [
    { date: "2026-12-02", side: "buy", price: "29.50" },
    { date: "2026-12-20", side: "buy", price: "31.00" },
    { date: "2026-12-09", side: "sell", price: "32.00" },
  ],
};
const alert = (price: string, extra: Partial<PriceAlert> = {}): PriceAlert => ({
  id: price,
  ticker: "PETR4",
  currency: "BRL",
  direction: "down",
  price,
  price_now: null,
  reached_on: null,
  ...extra,
});

describe("gráfico com indicadores", () => {
  it("lista a carteira antes dos acompanhados, sem repetir", () => {
    const item = (ticker: string, currency = "BRL") => ({
      ticker,
      currency,
      market_price: "1",
      day_change_pct: null,
    });
    const found = followedAssets(
      [item("WEGE3"), item("ABEV3")] as unknown as Position[],
      [item("WEGE3"), item("AAPL", "USD")] as unknown as WatchItem[],
    );
    expect(found.map((f) => [f.ticker, f.owned])).toEqual([
      ["ABEV3", true],
      ["WEGE3", true],
      ["AAPL", false],
    ]);
  });

  it("só desenha o indicador que existe no período", () => {
    expect(averageLines(CHART).map((line) => line.name)).toEqual(["Média de 20"]);
    expect(averageLines(CHART)[0].values).toEqual([null, 29, 30]);
    expect(bandLines(CHART)).toEqual([]);
  });

  it("põe cada negociação no pregão desenhado seguinte", () => {
    expect(tradeDots(CHART, "buy")).toEqual([null, 29.5, null]);
    expect(tradeDots(CHART, "sell")).toEqual([null, null, 32]);
  });

  it("deixa de fora o alerta que achataria o gráfico e o de outro ativo", () => {
    const shown = visibleAlerts(CHART, [
      alert("27.00"),
      alert("10.00"),
      alert("30.00", { ticker: "VALE3" }),
    ]);
    expect(shown.map((a) => a.price)).toEqual(["27.00"]);
  });

  it("lê o último ponto em palavras", () => {
    expect(averageReadings(CHART)[0].replace(/\u00a0/g, " ")).toBe(
      "10% acima da média de 20 pregões (R$ 30,00)",
    );
    expect(strengthText("75.0")).toContain("subiu rápido");
    expect(strengthText("20.0")).toContain("caiu rápido");
    expect(strengthText("50.0")).toContain("sem exagero");
    expect(strengthText(null)).toContain("faltam");
    const stats = periodStats(CHART);
    expect([stats.change, stats.low.date, stats.high.date]).toEqual([
      "10.00",
      "2026-12-04",
      "2026-12-09",
    ]);
    expect(alertText(alert("27.00")).replace(/\u00a0/g, " ")).toBe("cair até R$ 27,00");
  });
});
