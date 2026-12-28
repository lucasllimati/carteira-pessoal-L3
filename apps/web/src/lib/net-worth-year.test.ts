import { describe, expect, it } from "vitest";

import { netWorthYear } from "./net-worth-year";

const point = (month: string, invested: string, cards = "0.00") => ({
  month,
  invested,
  holdings: "100.00",
  accounts: "50.00",
  cards,
  total: "0.00",
});

describe("patrimônio no ano", () => {
  it("compara dezembro com dezembro e desconta o cartão das contas", () => {
    const parts = netWorthYear(
      [point("2024-12", "1000.00"), point("2025-12", "1500.00", "-20.00")],
      2025,
      "2026-12-27",
    );
    expect(parts?.[0]).toEqual({
      label: "Ações e fundos, pelo custo",
      start: "1000.00",
      end: "1500.00",
      diff: "500.00",
    });
    expect(parts?.[2]).toMatchObject({ start: "50.00", end: "30.00", diff: "-20.00" });
  });

  it("no ano em curso vai até o mês de hoje; sem começo, não inventa a diferença", () => {
    const parts = netWorthYear([point("2026-03", "9.00")], 2026, "2026-03-10");
    expect(parts?.[0]).toMatchObject({ start: null, end: "9.00", diff: null });
    expect(netWorthYear([], 2026, "2026-03-10")).toBeNull();
  });
});
