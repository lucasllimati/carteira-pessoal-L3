import { describe, expect, it } from "vitest";

import { initialValues, toInput, type Values } from "./income-form";

const base: Values = {
  mode: "per_share",
  pay_date: "2020-06-15",
  ticker: "hglg11",
  kind: "rendimento",
  amount: "",
  per_share: "1,10",
  currency: "BRL",
  ex_date: "2020-05-29",
  quantity: "",
};

describe("toInput: por cota", () => {
  it("manda o valor por cota e a data com, sem total nem quantidade", () => {
    expect(toInput(base)).toEqual({
      pay_date: "2020-06-15",
      ticker: "HGLG11",
      kind: "rendimento",
      per_share: "1.10",
      currency: "BRL",
      ex_date: "2020-05-29",
    });
  });

  it("pede a data com, que diz quantas cotas rendem", () => {
    expect(toInput({ ...base, ex_date: "" })).toBe(
      "Informe a data com: o valor é calculado pelas cotas que você tinha nela.",
    );
  });

  it("pede um valor por cota positivo", () => {
    expect(toInput({ ...base, per_share: "0" })).toMatch(/^Informe o valor por cota/);
  });
});

describe("toInput: total", () => {
  it("manda o total como antes", () => {
    const input = toInput({ ...base, mode: "total", amount: "12,34", per_share: "", ex_date: "" });
    expect(input).toEqual({
      pay_date: "2020-06-15",
      ticker: "HGLG11",
      kind: "rendimento",
      amount: "12.34",
      currency: "BRL",
      ex_date: null,
      quantity: null,
    });
  });
});

describe("initialValues", () => {
  const saved = {
    id: "i1",
    pay_date: "2020-06-15",
    ex_date: "2020-05-29",
    ticker: "HGLG11",
    kind: "rendimento" as const,
    amount: "1100.00",
    quantity: "1000",
    currency: "BRL" as const,
    source: "manual" as const,
    gross_amount: null,
    per_share: "1.1",
    import_file_name: null,
    created_at: "2026-01-01T00:00:00Z",
    edited_at: null,
  };

  it("novo provento começa por cota", () => {
    expect(initialValues(null).mode).toBe("per_share");
  });

  it("provento por cota abre por cota", () => {
    expect(initialValues(saved)).toMatchObject({ mode: "per_share", per_share: "1,1" });
  });

  it("provento só com total e o do extrato abrem pelo total", () => {
    expect(initialValues({ ...saved, per_share: null }).mode).toBe("total");
    expect(initialValues({ ...saved, per_share: null, source: "import" }).mode).toBe("total");
  });
});
