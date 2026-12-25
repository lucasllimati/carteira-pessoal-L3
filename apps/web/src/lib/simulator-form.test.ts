import { describe, expect, it } from "vitest";

import {
  defaultRates,
  nominalRate,
  readSimulator,
  shiftRate,
  type SimulatorFields,
} from "./simulator-form";

const FIELDS: SimulatorFields = {
  goal: "amount",
  start: "1000",
  monthly: "100",
  target: "50000",
  years: "10",
  rateKind: "yearly",
  low: "7",
  base: "10",
  high: "13",
  inflation: "4",
  raise: "4",
  fee: "",
  tax: "regressive",
  withdraw: "",
  withdrawYear: "",
  keepInvesting: false,
  volatility: "10",
  oneOffs: [],
};
const read = (part: Partial<SimulatorFields>, cdi: string | null = "14.90") =>
  readSimulator({ ...FIELDS, ...part }, cdi);

describe("taxas", () => {
  it("os outros cenários partem da base e nunca ficam negativos", () => {
    expect(defaultRates("yearly", "10,5")).toEqual({ low: "7,5", base: "10,5", high: "13,5" });
    expect(shiftRate("2", -3)).toBe("0");
    expect(defaultRates("cdi", "100")).toEqual({ low: "85", base: "100", high: "115" });
  });

  it("converte % do CDI e IPCA + taxa em rendimento ao ano", () => {
    expect(Number(nominalRate("cdi", "110", "10", "4"))).toBeCloseTo(11, 6);
    expect(Number(nominalRate("ipca", "6", null, "4"))).toBeCloseTo(10.24, 6);
    expect(nominalRate("yearly", "10.5", null, "4")).toBe("10.5");
  });
});

describe("campos", () => {
  it("campos opcionais vazios valem zero e não pedem ano de retirada", () => {
    const { input, errors } = read({});
    expect(errors).toBeNull();
    expect(input?.plan).toMatchObject({ months: 120, withdrawFrom: 0, feePct: "0" });
  });

  it("a retirada começa no primeiro mês do ano escolhido", () => {
    expect(read({ withdraw: "500", withdrawYear: "3" }).input?.plan.withdrawFrom).toBe(25);
    expect(read({ withdraw: "500", withdrawYear: "" }).errors).toHaveProperty("withdrawYear");
  });

  it("cada campo diz o próprio erro", () => {
    const { errors } = read({
      start: "abc",
      years: "51",
      base: "2000",
      oneOffs: [{ id: 7, kind: "in", year: "60", amount: "" }],
    });
    expect(Object.keys(errors ?? {}).sort()).toEqual([
      "amount-7",
      "base",
      "start",
      "year-7",
      "years",
    ]);
  });
});

describe("viver de renda", () => {
  it("a meta é o patrimônio que paga a renda sem gastar o principal", () => {
    const { input } = read({ goal: "income", target: "5000", tax: "none", inflation: "0" });
    // 10% ao ano ≈ 0,797% ao mês: 5.000 ÷ 0,00797 ≈ 627 mil.
    expect(Number(input?.target) / 627000).toBeCloseTo(1, 2);
  });

  it("com imposto precisa de mais; rendendo menos que a inflação, não existe", () => {
    const free = Number(read({ goal: "income", tax: "none" }).input?.target);
    expect(Number(read({ goal: "income" }).input?.target)).toBeGreaterThan(free);
    expect(read({ goal: "income", base: "3" }).input?.target).toBeNull();
  });
});
