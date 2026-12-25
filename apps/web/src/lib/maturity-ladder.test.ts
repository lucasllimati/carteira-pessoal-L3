import { describe, expect, it } from "vitest";

import type { Holding } from "./api";
import { maturityLadder, maturityYears } from "./maturity-ladder";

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

describe("maturityYears", () => {
  const cdi = { indexer: { kind: "cdi", rate: "110" } } as Partial<Holding>;
  const bond = (name: string) =>
    ({ asset_class: "tesouro", treasury: { bond: name, quantity: "1" } }) as Partial<Holding>;

  it("soma por ano e indexador, e mostra o ano em que nada vence", () => {
    const [brl] = maturityYears(
      [
        holding("10.10", "2026-12-31", cdi),
        holding("20.20", "2028-01-01", cdi),
        holding("30.30", "2028-06-01", bond("prefixado_juros")),
        holding("40.40", "2028-07-01"),
      ],
      "2026-12-05",
    );

    expect(brl.kinds).toEqual(["cdi", "prefixed", "other"]);
    expect(brl.years.map((y) => [y.key, y.total])).toEqual([
      ["2026", "10.10"],
      ["2027", "0.00"],
      ["2028", "90.90"],
    ]);
    expect(brl.years[2].parts).toMatchObject({ cdi: "20.20", prefixed: "30.30", other: "40.40" });
  });

  it("junta o que vence depois de dez anos na última coluna", () => {
    const [brl] = maturityYears(
      [holding("10.00", "2035-01-01", cdi), holding("20.00", "2065-12-15", bond("renda_mais"))],
      "2026-12-05",
    );

    expect(brl.years).toHaveLength(10);
    expect(brl.years[9]).toMatchObject({ key: "2035+", andLater: true, total: "30.00" });
    expect(brl.kinds).toEqual(["cdi", "ipca"]);
  });

  it("deixa de fora o vencido, o encerrado e a moeda que vence toda neste ano", () => {
    const result = maturityYears(
      [
        holding("10.00", "2026-12-04"),
        holding("10.00", "2030-01-01", { closed: true }),
        holding("10.00", "2026-12-20"),
        holding("10.00", null),
      ],
      "2026-12-05",
    );

    expect(result).toEqual([]);
  });
});
