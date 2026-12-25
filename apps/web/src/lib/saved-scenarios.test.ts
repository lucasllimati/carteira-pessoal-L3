import { describe, expect, it } from "vitest";

import type { ScenarioInputs } from "./api";
import { summarize, toFields, toInputs } from "./saved-scenarios";

const INPUTS: ScenarioInputs = {
  goal: "amount",
  start: "15000.10",
  monthly: "1000",
  target: "50000",
  years: 10,
  rate_kind: "yearly",
  low: "7.5",
  base: "10.5",
  high: "13.5",
  inflation: "0",
  raise_pct: "4",
  fee: "0",
  tax: "none",
  withdraw: "0",
  withdraw_year: null,
  keep_investing: false,
  volatility: "10",
  one_offs: [{ kind: "in", year: 5, amount: "20000.5" }],
};

describe("cenário guardado", () => {
  it("vai para os campos e volta igual", () => {
    expect(toInputs(toFields(INPUTS))).toEqual(INPUTS);
    const withdrawing = { ...INPUTS, withdraw: "3000", withdraw_year: 8 };
    expect(toInputs(toFields(withdrawing))).toEqual(withdrawing);
  });

  it("campo opcional vazio vira zero", () => {
    expect(toInputs({ ...toFields(INPUTS), fee: "", raise: "" })).toMatchObject({
      fee: "0",
      raise_pct: "0",
    });
  });

  it("resume o cenário base", () => {
    const row = summarize(
      { ...toFields(INPUTS), base: "0", start: "0", oneOffs: [], raise: "0" },
      null,
    );

    expect(row).toEqual({
      monthly: "1000",
      years: 10,
      rate: "0% ao ano",
      final: "120000.00",
      reached: 50,
    });
  });

  it("sem o CDI, o cenário em % do CDI não inventa resultado", () => {
    const fields = { ...toFields(INPUTS), rateKind: "cdi" as const, base: "100" };

    expect(summarize(fields, null)).toBeNull();
    expect(summarize(fields, "10.5")?.rate).toBe("100% do CDI");
  });
});
