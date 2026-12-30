import { describe, expect, it } from "vitest";

import type { Irpf } from "./api";
import { irpfSheets } from "./irpf-sheets";

const group = (code: string | null = null, items: [string, string][] = [], total = "0.00") => ({
  code,
  label: null,
  items: items.map(([ticker, amount]) => ({ ticker, amount })),
  total,
});
const EMPTY = {
  year: 2026,
  assets: [],
  pending: [],
  months: [],
  income: {
    dividends: group(),
    fii_income: group(),
    bonus: group(),
    jcp: group(),
    exempt_stock_gains: { code: null, label: null, amount: "0.00" },
  },
} as unknown as Irpf;
const sheet = (irpf: object, key: string) =>
  irpfSheets({ ...EMPTY, ...irpf } as Irpf).find((s) => s.key === key)!;

describe("irpfSheets", () => {
  it("ano sem nada: cinco fichas vazias", () => {
    const sheets = irpfSheets(EMPTY);
    expect(sheets).toHaveLength(5);
    expect(sheets.every((s) => s.empty)).toBe(true);
  });
  it("bens somam os dois anos e copiam uma linha por ativo", () => {
    const asset = {
      ticker: "ITSA4",
      code: "03.01",
      cnpj: null,
      description: "100 ações",
      cost_before: "10.50",
      cost: "20.00",
    };
    const bens = sheet({ assets: [asset, asset] }, "bens");
    expect(bens.totals.map((t) => t.value)).toEqual(["21.00", "40.00"]);
    expect(bens.copy.split("\n")[0]).toBe("03.01\tITSA4\tsem CNPJ\t100 ações\t10,50\t20,00");
  });
  it("diz quantos bens ficaram fora da soma e quando a ficha não tem nada", () => {
    expect(sheet({ pending: [{}] }, "bens").detail).toContain("fora desta soma: 1 bem");
    expect(sheet({}, "exclusiva").detail).toBe("Nenhum JCP nem aluguel no ano");
  });
  it("isentos juntam os códigos e o lucro isento", () => {
    const income = {
      ...EMPTY.income,
      dividends: group("09", [["ITSA4", "30.00"]], "30.00"),
      exempt_stock_gains: { code: "20", label: null, amount: "5.00" },
    };
    const isentos = sheet({ income }, "isentos");
    expect(isentos.totals[0].value).toBe("35.00");
    expect(isentos.path.at(-1)).toBe("Código 09, 20");
    expect(isentos.copy.split("\n")).toHaveLength(2);
  });
  it("aluguel de ações entra na tributação exclusiva", () => {
    expect(sheet({ lending: { net: "7.00" } }, "exclusiva")).toMatchObject({
      empty: false,
      totals: [{ value: "7.00" }],
    });
  });
  it("renda variável separa FII do resto", () => {
    const months = [
      {
        month: "2026-03",
        pools: [
          { pool: "comum", result: "100.00", tax: "15.00" },
          { pool: "day_trade", result: "-40.00", tax: "0.00" },
          { pool: "fii", result: "0.00", tax: "0.00" },
        ],
      },
    ];
    expect(sheet({ months }, "comuns").totals.map((t) => t.value)).toEqual(["60.00", "15.00"]);
    expect(sheet({ months }, "fii").empty).toBe(true);
  });
});
