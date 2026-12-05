import { describe, expect, it } from "vitest";

import type { Holding } from "./api";
import { maturityLadder } from "./maturity-ladder";

const holding = (
  current_value: string,
  maturity_date: string | null,
  extra: Partial<Holding> = {},
) =>
  ({
    asset_class: "renda_fixa",
    currency: "BRL",
    closed: false,
    current_value,
    maturity_date,
    ...extra,
  }) as Holding;

describe("maturityLadder", () => {
  it("separa por prazo, contando os dias a partir de hoje", () => {
    const [brl] = maturityLadder(
      [
        holding("10.00", "2026-12-01"),
        holding("20.00", "2026-12-05"),
        holding("30.00", "2027-01-04"),
        holding("40.00", "2027-01-05"),
        holding("50.00", "2027-12-05"),
        holding("60.00", "2027-12-06"),
        holding("70.00", null),
        holding("0.50", null),
      ],
      "2026-12-05",
    );

    expect(brl.rows.map((r) => [r.key, r.total, r.count])).toEqual([
      ["overdue", "10.00", 1],
      ["month", "50.00", 2],
      ["quarter", "40.00", 1],
      ["year", "50.00", 1],
      ["later", "60.00", 1],
      ["unknown", "70.50", 2],
    ]);
  });

  it("ignora encerrado, zerado e o que não vence", () => {
    const result = maturityLadder(
      [
        holding("10.00", "2027-01-01", { closed: true }),
        holding("0.00", "2027-01-01"),
        holding("10.00", null, { asset_class: "cripto" }),
        holding("10.00", null),
      ],
      "2026-12-05",
    );

    expect(result).toEqual([]);
  });
});
