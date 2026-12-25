import { describe, expect, it } from "vitest";

import { incomeSnowball } from "./income-snowball";
import type { YearRow } from "./year-by-year";

const row = (year: number, newMoney: string, income: string, partial = false) =>
  ({ year, partial, newMoney, income }) as YearRow;

describe("incomeSnowball", () => {
  it("separa o dinheiro novo entre proventos e bolso, do ano mais antigo ao mais novo", () => {
    const years = incomeSnowball([row(2025, "1000.00", "250.10"), row(2024, "2000.00", "100.00")]);

    expect(years).toEqual([
      {
        year: 2024,
        partial: false,
        income: "100.00",
        fromIncome: "100.00",
        fromPocket: "1900.00",
        coveredPct: "5.00",
        accumulated: "100.00",
      },
      {
        year: 2025,
        partial: false,
        income: "250.10",
        fromIncome: "250.10",
        fromPocket: "749.90",
        coveredPct: "25.01",
        accumulated: "350.10",
      },
    ]);
  });

  it("não passa de 100% e não leva a sobra para o ano seguinte", () => {
    const [first, second] = incomeSnowball([
      row(2024, "100.00", "300.00"),
      row(2025, "100.00", "0.00"),
    ]);

    expect(first).toMatchObject({ fromIncome: "100.00", fromPocket: "0.00", coveredPct: "100.00" });
    expect(second).toMatchObject({ fromIncome: "0.00", fromPocket: "100.00", coveredPct: "0.00" });
  });

  it("ano em que se vendeu mais do que se comprou não tem percentual", () => {
    expect(incomeSnowball([row(2025, "-500.00", "80.00")])[0]).toMatchObject({
      fromIncome: "0.00",
      fromPocket: "0.00",
      coveredPct: null,
      accumulated: "80.00",
    });
  });

  it("some sem nenhum provento", () => {
    expect(incomeSnowball([row(2025, "500.00", "0.00")])).toEqual([]);
    expect(incomeSnowball([])).toEqual([]);
  });
});
