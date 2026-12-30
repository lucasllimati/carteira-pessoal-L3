import { describe, expect, it } from "vitest";

import { leftoverPlan } from "./leftover";

const loan = (id: string, balance: string, yearly_pct: string, next_payment: string | null) => ({
  id,
  name: id,
  balance,
  yearly_pct,
  next_payment,
});
const objective = (id: string, target: string, target_month: string | null, saved = "0.00") => ({
  id,
  name: id,
  target,
  target_month,
  saved,
  account_id: null,
  holding_id: null,
  follows: null,
  ticker: null,
  category_id: null,
  box: null,
});
const BASE: Parameters<typeof leftoverPlan>[0] = {
  leftover: "1000.00",
  reserve: { current_value: "6000.00", locked_value: "0.00", goal: { target: "6000.00" } },
  closed: [{ month: "2026-11", currency: "BRL", income: "3000.00", expense: "2000.00" }],
  loans: [],
  objectives: [],
  accounts: [],
  today: "2026-12-10",
};
const amounts = (input: Parameters<typeof leftoverPlan>[0]) =>
  leftoverPlan(input).map((step) => [step.key, step.amount]);

describe("para onde vai o que sobrou", () => {
  it("segue a ordem: reserva, dívida mais cara, objetivos com prazo e investir", () => {
    const input = {
      ...BASE,
      leftover: "1000.01",
      reserve: { current_value: "5900.00", locked_value: "0.00", goal: { target: "6000.00" } },
      loans: [
        loan("carro", "200.00", "20.00", "50.00"),
        loan("cartao", "150.00", "300.00", "50.00"),
      ],
      objectives: [
        objective("depois", "1000.00", "2027-10"),
        objective("antes", "600.00", "2027-02"),
        objective("sem-prazo", "900.00", null),
      ],
    };

    expect(amounts(input)).toEqual([
      ["reserve", "100.00"],
      ["loan-cartao", "150.00"],
      ["loan-carro", "200.00"],
      ["objective-antes", "300.00"],
      ["objective-depois", "100.00"],
      ["invest", "150.01"],
    ]);
  });

  it("para quando o dinheiro acaba", () => {
    const reserve = { current_value: "0.00", locked_value: "0.00", goal: { target: "6000.00" } };

    expect(amounts({ ...BASE, reserve })).toEqual([["reserve", "1000.00"]]);
  });

  it("sem meta de reserva, usa seis meses de gasto e não conta o que está preso", () => {
    const reserve = { current_value: "12000.00", locked_value: "400.00", goal: null };

    expect(amounts({ ...BASE, reserve })).toEqual([
      ["reserve", "400.00"],
      ["invest", "600.00"],
    ]);
  });

  it("deixa de lado a dívida barata, a terminada e o objetivo que não dá para medir", () => {
    const input = {
      ...BASE,
      loans: [loan("casa", "90000.00", "9.00", "800.00"), loan("paga", "0.00", "90.00", null)],
      objectives: [
        { ...objective("viagem", "500.00", "2027-01"), account_id: "sumiu" },
        objective("pronto", "500.00", "2027-01", "500.00"),
      ],
    };

    expect(amounts(input)).toEqual([["invest", "1000.00"]]);
  });

  it("sem sobra, não sugere nada", () => {
    expect(leftoverPlan({ ...BASE, leftover: "-10.00" })).toEqual([]);
    expect(leftoverPlan({ ...BASE, leftover: "0.00" })).toEqual([]);
  });
});
