import { expect, it } from "vitest";

import { againstNormal } from "./month-normal";

const row = (category_id: string | null, values: string[]) => ({
  category_id,
  values,
  total: "0.00",
  average: "0.00",
});

it("compara com a média dos meses anteriores com gasto, sem o mês escolhido", () => {
  const { months, rows } = againstNormal({
    months: ["2026-09", "2026-10", "2026-11", "2026-12"],
    rows: [
      row("m", ["0.00", "100.00", "200.00", "120.00"]),
      row(null, ["0.00", "0.00", "10.00", "90.00"]),
      row("x", ["0.00", "0.00", "0.00", "0.00"]),
    ],
  });
  expect(months).toBe(2);
  expect(rows).toEqual([
    { key: "none", now: "90.00", normal: "5.00", gap: "85.00" },
    { key: "m", now: "120.00", normal: "150.00", gap: "-30.00" },
  ]);
});

it("sem mês anterior com gasto, não há normal", () => {
  expect(againstNormal({ months: ["2026-12"], rows: [row("m", ["9.00"])] })).toEqual({
    months: 0,
    rows: [],
  });
});
