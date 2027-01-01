import { describe, expect, it } from "vitest";

import { belowCeiling, portfolioAlerts } from "./alerts";
import type { ClassSlice, Position, WatchItem } from "./api";

const base: Omit<Position, "ticker"> = {
  quantity: "1",
  average_cost: "10",
  total_cost: "10.00",
  currency: "BRL",
  market_price: null,
  market_value: null,
  unrealized_profit: null,
  unrealized_pct: null,
  day_change_pct: null,
  price_vs_average_pct: null,
  quote_as_of: null,
  weight_pct: "10.00",
  asset_class: "acoes",
  cost_pending: false,
  income_received: "0.00",
  total_return: null,
  total_return_pct: null,
  day_change: null,
  ceiling_price: null,
  ceiling_gap_pct: null,
  bazin_ceiling: null,
  recurring_per_share: null,
  months_held: null,
  class_weight_pct: "50.00",
  target_pct: null,
  target_gap: null,
};
const position = (ticker: string, extra: Partial<Position> = {}): Position => ({
  ticker,
  ...base,
  ...extra,
});
const slice = (target: string | null): ClassSlice => ({
  currency: "BRL",
  asset_class: "acoes",
  current_value: "10.00",
  total_cost: "10.00",
  weight_pct: "100.00",
  target_pct: target,
  positions: 1,
  target_gap: null,
});
const watch = (ticker: string, gap: string | null): WatchItem => ({
  ticker,
  currency: "BRL",
  asset_class: "acoes",
  ceiling_price: "10",
  max_price_to_book: null,
  priority: null,
  note: null,
  market_price: "9",
  quote_as_of: null,
  day_change_pct: null,
  ceiling_gap_pct: gap,
});

const kinds = (alerts: ReturnType<typeof portfolioAlerts>) => alerts.map((a) => a.kind);

describe("portfolioAlerts", () => {
  it("pede metas por classe quando não há nenhuma", () => {
    expect(
      kinds(
        portfolioAlerts({ positions: [position("A")], classes: [slice(null)], currency: "BRL" }),
      ),
    ).toEqual(["class_targets"]);
  });

  it("com metas por classe, pede as metas dos ativos", () => {
    expect(
      kinds(
        portfolioAlerts({
          positions: [position("A")],
          classes: [slice("100.00")],
          currency: "BRL",
        }),
      ),
    ).toEqual(["ticker_targets"]);
  });

  it("conta custo a informar, acima do teto e lista abaixo do teto", () => {
    const alerts = portfolioAlerts({
      positions: [
        position("A", { cost_pending: true, target_pct: "100.00" }),
        position("B", { ceiling_gap_pct: "-3.00" }),
      ],
      classes: [slice("100.00")],
      watch: [watch("W1", "5.00"), watch("W2", "-1.00"), watch("W3", null)],
      currency: "BRL",
    });

    expect(alerts.map((a) => [a.kind, a.count])).toEqual([
      ["cost_pending", 1],
      ["above_ceiling", 1],
      ["watch_below_ceiling", 1],
    ]);
  });

  it("conta os acompanhados no P/VP máximo, só em reais", () => {
    const base = { positions: [], classes: [slice("100.00")], belowBook: 2 };
    const book = (currency: "BRL" | "USD") =>
      portfolioAlerts({ ...base, currency }).find((a) => a.kind === "watch_below_book")?.count;

    expect([book("BRL"), book("USD")]).toEqual([2, undefined]);
  });

  it("não avisa da lista abaixo do teto quando a cotação parou", () => {
    const base = {
      positions: [position("A", { target_pct: "100.00" })],
      classes: [slice("100.00")],
      today: "2026-12-25",
      currency: "BRL" as const,
    };
    const quoted = (quote_as_of: string) =>
      kinds(portfolioAlerts({ ...base, watch: [{ ...watch("W1", "5.00"), quote_as_of }] }));

    expect(quoted("2026-12-23T18:00:00Z")).toEqual(["watch_below_ceiling"]);
    expect(quoted("2026-12-01T18:00:00Z")).toEqual([]);
  });

  it("só conta a moeda escolhida e ignora da lista quem já está na carteira", () => {
    const alerts = portfolioAlerts({
      positions: [
        position("A", { target_pct: "100.00" }),
        position("VOO", { currency: "USD", cost_pending: true, ceiling_gap_pct: "-1.00" }),
      ],
      classes: [slice("100.00")],
      watch: [watch("A", "5.00"), { ...watch("SCHD", "5.00"), currency: "USD" }],
      currency: "BRL",
    });

    expect(alerts).toEqual([]);
  });

  it("avisa as classes cujas metas dos ativos não somam 100%", () => {
    const alerts = portfolioAlerts({
      positions: [position("A", { target_pct: "60.00" }), position("B", { asset_class: "fiis" })],
      classes: [slice("100.00")],
      tickerTargets: [
        { currency: "BRL", asset_class: "acoes", ticker: "A", target_pct: "60.00" },
        { currency: "BRL", asset_class: "fiis", ticker: "B", target_pct: "100.00" },
        { currency: "USD", asset_class: "stocks", ticker: "VOO", target_pct: "50.00" },
      ],
      currency: "BRL",
    });

    expect(alerts.map((a) => [a.kind, a.count])).toEqual([["ticker_targets_sum", 1]]);
  });
});

describe("belowCeiling", () => {
  it("conta os ativos com cotação no preço teto ou abaixo dele, em qualquer moeda", () => {
    const positions = [
      position("ITSA4", { ceiling_gap_pct: "4.20" }),
      position("BBAS3", { ceiling_gap_pct: "0.00" }),
      position("PETR4", { ceiling_gap_pct: "-3.10" }),
      position("WEGE3", { ceiling_gap_pct: null }),
      position("VOO", { currency: "USD", ceiling_gap_pct: "1.00" }),
      position("OIBR3", { ceiling_gap_pct: "50.00", quote_as_of: "2026-12-01" }), // parada
    ];

    expect(belowCeiling(positions, "2026-12-15").map((p) => p.ticker)).toEqual([
      "ITSA4",
      "BBAS3",
      "VOO",
    ]);
  });
});
