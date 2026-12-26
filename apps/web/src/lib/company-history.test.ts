import { expect, it } from "vitest";

import { companyYears } from "./company-history";

const year = (y: number, profit: string, equity = "1000") => ({ year: y, profit, equity });

it("calcula o retorno e a variação, e diz em palavras quando há prejuízo", () => {
  const rows = companyYears([
    year(2021, "100"),
    year(2022, "150"),
    year(2023, "-50"),
    year(2024, "-20", "-10"),
    year(2025, "80"),
  ]);
  expect(rows.map((r) => r.change)).toEqual([
    null,
    "+50,00%",
    "virou prejuízo",
    "prejuízo menor",
    "voltou ao lucro",
  ]);
  expect(rows.map((r) => r.roe)).toEqual(["10.00", "15.00", "-5.00", null, "8.00"]);
});

it("ano que falta no meio não vira comparação", () => {
  expect(companyYears([year(2021, "100"), year(2023, "200")])[1].change).toBeNull();
});
