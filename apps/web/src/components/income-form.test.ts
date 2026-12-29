import { describe, expect, it } from "vitest";

import { initialValues, toInput, type Values } from "./income-form";

const base: Values = {
  mode: "per_share",
  pay_date: "2020-06-15",
  ticker: "hglg11",
  kind: "rendimento",
  amount: "",
  per_share: "1,10",
  reimbursement: false,
  currency: "BRL",
  ex_date: "2020-05-29",
  quantity: "",
  withheld: "",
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

describe("toInput: imposto retido lá fora", () => {
  const usd: Values = {
    ...base,
    mode: "total",
    ticker: "voo",
    kind: "dividendo",
    amount: "7,00",
    per_share: "",
    currency: "USD",
    ex_date: "",
  };

  it("manda o retido junto com o total em dólar", () => {
    expect(toInput({ ...usd, withheld: "3,00" })).toMatchObject({
      amount: "7.00",
      withheld: "3.00",
    });
  });

  it("em branco vai sem o retido", () => {
    expect(toInput(usd)).not.toHaveProperty("withheld");
  });

  it("recusa um retido inválido", () => {
    expect(toInput({ ...usd, withheld: "abc" })).toMatch(/^Imposto retido inválido/);
  });

  it("em reais ignora o campo", () => {
    expect(toInput({ ...usd, currency: "BRL", withheld: "3,00" })).not.toHaveProperty("withheld");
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
    per_unit: null,
    reimbursement: false,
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

  it("provento em dólar com bruto abre com o imposto retido", () => {
    const dollar = { ...saved, per_share: null, currency: "USD" as const, amount: "7.00" };
    expect(initialValues({ ...dollar, gross_amount: "10.00" }).withheld).toBe("3,00");
    expect(initialValues(dollar).withheld).toBe("");
    expect(initialValues({ ...dollar, gross_amount: "10.00", source: "auto" }).withheld).toBe("");
  });

  it("provento só com total e o do extrato abrem pelo total", () => {
    expect(initialValues({ ...saved, per_share: null }).mode).toBe("total");
    expect(initialValues({ ...saved, per_share: null, source: "import" }).mode).toBe("total");
  });
});

describe("reembolso de ação alugada", () => {
  const paid = { ...initialValues(null), mode: "total" as const, ticker: "itsa4", amount: "7,00" };

  it("só vai no total em reais", () => {
    expect(toInput({ ...paid, reimbursement: true })).toMatchObject({ reimbursement: true });
    expect(toInput(paid)).not.toHaveProperty("reimbursement");
    expect(toInput({ ...paid, reimbursement: true, currency: "USD" })).not.toHaveProperty(
      "reimbursement",
    );
  });
});
