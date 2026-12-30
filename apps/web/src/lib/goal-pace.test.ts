import { describe, expect, it } from "vitest";

import type { NetWorthPoint, Position, Snapshot, SpendingHistory } from "./api";
import {
  followAsset,
  followFixedIncome,
  followSpending,
  incomePace,
  monthAtPace,
} from "./goal-pace";
import { shiftMonth } from "./finance";
import { incomeArrival } from "./pace";

const NOW = "2026-12";
const back = (n: number) => shiftMonth(NOW, -n);

describe("monthAtPace", () => {
  it("arredonda o mês para cima e não promete o que não anda", () => {
    expect(monthAtPace("1000.00", "300.00", NOW)).toBe("2027-04");
    expect(monthAtPace("0.00", "0.00", NOW)).toBe(NOW);
    expect(monthAtPace("10.00", "0.00", NOW)).toBeNull();
    expect(monthAtPace("10.00", "-1.00", NOW)).toBeNull();
    expect(monthAtPace("1000000.00", "1.00", NOW)).toBeNull();
  });
});

describe("followAsset", () => {
  const position = (currency: "BRL" | "USD") =>
    ({ ticker: "AAPL", currency, market_value: "2200.00", total_cost: "900.00" }) as Position;
  const old = (currency: "BRL" | "USD") =>
    [
      {
        currency,
        assets: [{ ticker: "AAPL", then: { value: "1000.00" }, now: { value: "2200.00" } }],
      },
    ] as Snapshot[];
  it("compara o valor de hoje com o de um ano atrás", () => {
    expect(followAsset("AAPL", [position("BRL")], old("BRL"), null)).toMatchObject({
      current: "2200.00",
      perMonth: "100.00",
    });
  });
  it("em dólar converte; sem cotação, não inventa", () => {
    expect(followAsset("AAPL", [position("USD")], old("USD"), "5")).toMatchObject({
      current: "11000.00",
      perMonth: "500.00",
    });
    expect(followAsset("AAPL", [position("USD")], old("USD"), null).current).toBeNull();
  });
  it("quem ainda não tem o ativo parte do zero, sem ritmo", () => {
    expect(followAsset("WEGE3", [], [], null)).toMatchObject({ current: "0.00", perMonth: null });
  });
});

describe("followFixedIncome", () => {
  const point = (month: string, holdings: string) => ({ month, holdings }) as NetWorthPoint;
  it("usa os meses fechados para o ritmo e o de agora para o valor", () => {
    const points = [point(back(3), "100.00"), point(back(1), "300.00"), point(NOW, "350.00")];
    expect(followFixedIncome(points, NOW)).toMatchObject({ current: "350.00", perMonth: "200.00" });
    expect(followFixedIncome([point(NOW, "350.00")], NOW).perMonth).toBeNull();
    expect(followFixedIncome([], NOW).current).toBe("0.00");
  });
});

describe("followSpending", () => {
  const history = (values: string[]): SpendingHistory => ({
    months: values.map((_, i) => back(values.length - 1 - i)),
    rows: [{ category_id: "c1", values, total: "0.00", average: "0.00" }],
  });
  it("média de três meses fechados; o ritmo é a queda", () => {
    const seven = history(["900.00", "900.00", "900.00", "600.00", "600.00", "600.00", "50.00"]);
    expect(followSpending("c1", seven, NOW)).toMatchObject({
      current: "600.00",
      perMonth: "100.00",
      limit: true,
    });
  });
  it("categoria sem gasto vale zero; apagada, não tem valor", () => {
    const seven = history(Array(7).fill("10.00"));
    expect(followSpending("outra", seven, NOW).current).toBe("0.00");
    expect(followSpending(null, seven, NOW).current).toBeNull();
    expect(followSpending("c1", history(["10.00", "10.00"]), NOW).current).toBeNull();
  });
});

describe("renda passiva", () => {
  const months = (first: number, amount: (ago: number) => string) =>
    Array.from({ length: first }, (_, i) => ({
      month: back(first - i),
      currency: "BRL" as const,
      amount: amount(first - i),
    }));
  it("compara 12 meses com os 12 anteriores, ou 6 com 6", () => {
    expect(
      incomePace(
        months(24, (ago) => (ago > 12 ? "100.00" : "220.00")),
        NOW,
      ),
    ).toEqual({
      perMonth: "10.00",
      window: 12,
    });
    expect(
      incomePace(
        months(12, (ago) => (ago > 6 ? "100.00" : "160.00")),
        NOW,
      )?.window,
    ).toBe(6);
    expect(
      incomePace(
        months(5, () => "1.00"),
        NOW,
      ),
    ).toBeNull();
  });
  it("a frase diz a data, ou por que não há", () => {
    const rising = months(24, (ago) => (ago > 12 ? "100.00" : "220.00"));
    expect(incomeArrival("30.00", rising, NOW)).toContain("março de 2027");
    expect(
      incomeArrival(
        "30.00",
        months(24, () => "100.00"),
        NOW,
      ),
    ).toContain("sem data");
    expect(incomeArrival("30.00", [], NOW)).toContain("um ano de proventos");
  });
});
