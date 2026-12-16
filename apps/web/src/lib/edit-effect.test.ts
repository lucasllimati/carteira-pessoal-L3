import { describe, expect, it } from "vitest";

import type { IncomeEventItem, TradeInput, TradeItem } from "./api";
import { incomeAfter, incomeText, tradeChange, tradeTotal } from "./edit-effect";

const input = { ticker: "PETR4", trade_date: "2021-04-10" } as TradeInput;
const saved = { ticker: "PETR3", trade_date: "2020-03-18" } as TradeItem;
const event = (ticker: string, day: string, perShare: string | null, ex: string | null = null) =>
  ({ ticker, pay_date: day, ex_date: ex, per_share: perShare }) as IncomeEventItem;

it("tradeChange: na edição vale a data mais antiga e os dois códigos", () => {
  expect(tradeChange(saved, input)).toEqual({ tickers: ["PETR4", "PETR3"], since: "2020-03-18" });
  expect(tradeChange(null, input)).toEqual({ tickers: ["PETR4"], since: "2021-04-10" });
});

describe("incomeAfter", () => {
  it("separa o que acompanha a quantidade do que tem total fixo", () => {
    const change = { tickers: ["PETR4"], since: "2020-03-18" };
    const events = [
      event("PETR4", "2020-05-20", "1.10"),
      event("PETR4", "2020-03-20", "1.10", "2020-03-01"), // data com antes da mudança
      event("PETR4", "2021-05-20", null),
      event("VALE3", "2021-05-20", null),
    ];
    expect(incomeAfter(change, events)).toEqual({ rescaled: 1, fixed: 1 });
  });

  it("texto no singular, no plural e vazio", () => {
    expect(incomeText({ rescaled: 0, fixed: 0 })).toContain("Nenhum provento");
    expect(incomeText({ rescaled: 1, fixed: 2 })).toBe(
      "1 provento por cota acompanha a quantidade nova. 2 proventos com total fixo ficaram como estavam: confira.",
    );
  });
});

it("tradeTotal: multiplica exato e arredonda em centavos", () => {
  expect(tradeTotal("300", "14.80")).toBe("4440.00");
  expect(tradeTotal("0.05", "15300.005")).toBe("765.00");
  expect(tradeTotal("0.001", "1")).toBe("0.00");
  expect(tradeTotal("2640000", "10")).toBe("26400000.00");
  expect(tradeTotal("", "10")).toBeNull();
});
