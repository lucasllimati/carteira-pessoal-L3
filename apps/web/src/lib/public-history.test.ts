import { describe, expect, it } from "vitest";

import { hasPublicHistory, splitText, yearColumns } from "./public-history";

const split = (numerator: string, denominator: string) =>
  splitText({ ex_date: "2020-08-31", numerator, denominator });

describe("histórico público do ativo", () => {
  it("descreve desdobramento, grupamento e proporção quebrada", () => {
    expect(split("4", "1")).toBe("cada ação virou 4");
    expect(split("1", "10")).toBe("10 ações viraram 1");
    expect(split("11", "10")).toBe("cada 10 ações viraram 11");
  });

  it("completa com zero o ano sem pagamento, do antigo ao novo, até o limite", () => {
    const years = [
      { year: 2026, per_share: "2", payments: 4 },
      { year: 2023, per_share: "1", payments: 1 },
    ];
    expect(yearColumns(years, 2026).map((y) => [y.year, y.per_share])).toEqual([
      [2023, "1"],
      [2024, "0"],
      [2025, "0"],
      [2026, "2"],
    ]);
    expect(yearColumns(years, 2026, 2).map((y) => y.year)).toEqual([2025, 2026]);
    expect(yearColumns([], 2026)).toEqual([]);
  });

  it("só vale para o que tem código de bolsa", () => {
    expect(hasPublicHistory("stocks")).toBe(true);
    expect(hasPublicHistory(null)).toBe(true);
    expect(hasPublicHistory("tesouro")).toBe(false);
    expect(hasPublicHistory("cripto")).toBe(false);
  });
});
