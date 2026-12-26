import { describe, expect, it } from "vitest";

import type { ClassSlice, IncomeAnalysis, Portfolio, Position, SharedFinance } from "./api";
import {
  flowsInReais,
  incomeAnalysisInReais,
  portfolioInReais,
  sharedFinanceInReais,
  valueHistoryInReais,
} from "./in-reais";

const RATE = "5.0000";

const position = (ticker: string, currency: "BRL" | "USD", value: string) =>
  ({
    ticker,
    currency,
    asset_class: "etfs",
    custom_class: null,
    average_cost: "1.00",
    total_cost: value,
    market_value: value,
    unrealized_profit: "0.00",
    income_received: "0.00",
    total_return: "0.00",
    day_change: null,
    target_gap: null,
    market_price: null,
    ceiling_price: null,
    bazin_ceiling: null,
    recurring_per_share: null,
  }) as unknown as Position;
const summary = (currency: "BRL" | "USD", value: string) => ({
  currency,
  total_cost: value,
  realized_profit: "0.00",
  market_value: value,
  unrealized_profit: "0.00",
  positions_without_quote: 0,
  current_value: value,
  holdings_value: "0.00",
  net_worth: value,
  income_received: "0.00",
  total_return: "0.00",
  total_return_pct: "0.00",
});
const slice = (currency: "BRL" | "USD", value: string) =>
  ({
    currency,
    asset_class: "etfs",
    custom_class: null,
    current_value: value,
    total_cost: value,
    positions: 1,
    weight_pct: "100.00",
    target_pct: "100.00",
    target_gap: "0.00",
  }) as ClassSlice;

describe("portfolioInReais", () => {
  const data = {
    summary: [summary("BRL", "500.00"), summary("USD", "100.00")],
    positions: [position("IVVB11", "BRL", "500.00"), position("VOO", "USD", "100.00")],
    classes: [slice("BRL", "500.00"), slice("USD", "100.00")],
    holdings: [],
    realized: [],
    trading_costs: [],
  } as unknown as Portfolio;

  it("soma as duas moedas e refaz os pesos sobre o total", () => {
    const all = portfolioInReais(data, RATE);
    expect(all.summary).toHaveLength(1);
    expect(all.summary[0].net_worth).toBe("1000.00");
    expect(all.positions.map((p) => [p.ticker, p.total_cost, p.weight_pct])).toEqual([
      ["IVVB11", "500.00", "50.00"],
      ["VOO", "500.00", "50.00"],
    ]);
  });

  it("junta a mesma classe e não mostra meta, que é de cada moeda", () => {
    const [only, ...others] = portfolioInReais(data, RATE).classes;
    expect(others).toEqual([]);
    expect(only).toMatchObject({ current_value: "1000.00", positions: 2, target_pct: null });
  });
});

describe("séries e grupos em reais", () => {
  it("soma as compras do mesmo mês", () => {
    const flow = (currency: "BRL" | "USD") => ({
      month: "2026-01",
      currency,
      bought: "10.00",
      sold: "4.00",
      invested: "6.00",
    });
    expect(flowsInReais([flow("BRL"), flow("USD")], RATE)).toEqual([
      { month: "2026-01", currency: "BRL", bought: "60.00", sold: "24.00", invested: "36.00" },
    ]);
  });

  it("na evolução, o dia em que só uma bolsa abriu repete o último valor da outra", () => {
    const history = (currency: "BRL" | "USD", dates: string[]) =>
      ({
        currency,
        points: dates.map((date) => ({
          date,
          invested: "10.00",
          market_value: "12.00",
          income: "0.00",
          gain: "2.00",
          contributed: "10.00",
          without_price: 0,
        })),
      }) as unknown as Parameters<typeof valueHistoryInReais>[0];
    const all = valueHistoryInReais(
      history("BRL", ["2026-01-02", "2026-01-05"]),
      history("USD", ["2026-01-02", "2026-01-06"]),
      RATE,
    );
    expect(all.points.map((p) => [p.date, p.invested])).toEqual([
      ["2026-01-02", "60.00"],
      ["2026-01-05", "60.00"],
      ["2026-01-06", "60.00"],
    ]);
  });

  it("nos proventos, o grupo das duas moedas não inventa em quantos meses pagou", () => {
    const group = (currency: "BRL" | "USD") => ({
      key: "etfs",
      currency,
      total: "10.00",
      monthly_average: "1.00",
      months_paid: 3,
      share_pct: "100.00",
    });
    const total = (currency: "BRL" | "USD") => ({
      currency,
      total: "10.00",
      monthly_average: "1.00",
    });
    const data = {
      totals: [total("BRL"), total("USD")],
      by_month: [],
      rolling_average: [],
      by_class: [group("BRL"), group("USD")],
      by_kind: [],
      by_sector: [],
      by_ticker: [],
      by_origin: [],
      by_code: [],
      month_split: [],
    } as unknown as IncomeAnalysis;
    const [all] = incomeAnalysisInReais(data, RATE).by_class;
    expect(all).toMatchObject({ total: "60.00", months_paid: null, share_pct: "100.00" });
  });

  it("nas Finanças da família, junta contas, mês e categorias", () => {
    const data: SharedFinance = {
      month: "2026-12",
      balances: [
        { currency: "BRL", cash: "100.00", cards: "-10.00" },
        { currency: "USD", cash: "10.00", cards: "0.00" },
      ],
      flows: [],
      categories: [
        { name: null, kind: "expense", currency: "BRL", total: "5.00" },
        { name: null, kind: "expense", currency: "USD", total: "1.00" },
      ],
    };
    const all = sharedFinanceInReais(data, RATE);
    expect(all.balances).toEqual([{ currency: "BRL", cash: "150.00", cards: "-10.00" }]);
    expect(all.categories.map((c) => c.total)).toEqual(["10.00"]);
  });
});
