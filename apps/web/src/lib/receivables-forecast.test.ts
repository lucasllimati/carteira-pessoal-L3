import { describe, expect, it } from "vitest";

import type { CashAhead, Receivable } from "./api";
import { addDays } from "./agenda";
import { horizon, receivablesForecast, shortDay, shortWithout } from "./receivables-forecast";

const TODAY = "2027-01-01";
const owed = (change: Partial<Receivable>): Receivable => ({
  id: "a",
  who: "Ana",
  note: null,
  amount: "100.00",
  currency: "BRL",
  remind_on: "2027-01-05",
  monthly: false,
  settled_on: null,
  expense: null,
  since: TODAY,
  given_up_on: null,
  payment: null,
  details: null,
  lent_on: null,
  due_on: null,
  income: null,
  ...change,
});
/** R$ 50,00 hoje e uma conta de R$ 80,10 no dia 3. */
const cash = (days = 45): CashAhead => ({
  start: "50.00",
  days: Array.from({ length: days + 1 }, (_, n) => ({
    day: addDays(TODAY, n),
    balance: n < 2 ? "50.00" : "-30.10",
    items: [],
  })),
  short_on: "2027-01-03",
  missing: "30.10",
  saved: "0.00",
  owed: "0.00",
});

describe("receivablesForecast", () => {
  it("soma cada pagamento no dia de cobrar, por cima do saldo previsto", () => {
    const found = receivablesForecast(
      [owed({}), owed({ id: "b", who: "Caio", amount: "20.05", remind_on: "2027-01-10" })],
      cash(),
      TODAY,
    );
    expect(found?.last).toMatchObject({
      day: "2027-01-10",
      without: "-30.10",
      expected: "89.95",
    });
    expect(found?.total).toBe("120.05");
    expect(found && shortDay(found)?.day).toBe("2027-01-03");
  });

  it("o atrasado conta hoje e cobre a falta", () => {
    const found = receivablesForecast([owed({ remind_on: "2026-12-20" })], cash(), TODAY);
    expect(found?.overdue).toBe(1);
    expect(found?.last).toMatchObject({ day: TODAY, expected: "150.00" });
    expect(found && shortDay(found)).toBeNull();
    expect(found && shortWithout(found)?.day).toBe("2027-01-03");
  });

  it("o de todo mês repete, sem pular o mês curto", () => {
    const found = receivablesForecast(
      [owed({ remind_on: "2027-01-31", monthly: true })],
      cash(90),
      TODAY,
    );
    const paid = found?.days.filter((d) => d.payments.length > 0).map((d) => d.day);
    expect(paid).toEqual(["2027-01-31", "2027-02-28", "2027-03-31"]);
    const late = receivablesForecast(
      [owed({ remind_on: "2026-10-05", monthly: true })],
      cash(),
      TODAY,
    );
    expect(late?.total).toBe("300.00");
  });

  it("sem dia, em dólar ou longe demais fica de fora, e é dito", () => {
    const out = [
      owed({ remind_on: null }),
      owed({ currency: "USD" }),
      owed({ remind_on: "2028-01-01" }),
    ];
    expect(receivablesForecast(out, cash(), TODAY)).toBeNull();
    expect(receivablesForecast([...out, owed({})], cash(), TODAY)?.left).toBe(3);
  });

  it("olha até o último dia de cobrar, com o teto da API", () => {
    expect(horizon([owed({})], TODAY)).toBe(45);
    expect(horizon([owed({ remind_on: "2027-03-02" })], TODAY)).toBe(67);
    expect(horizon([owed({ remind_on: "2030-01-01" })], TODAY)).toBe(180);
  });
});
