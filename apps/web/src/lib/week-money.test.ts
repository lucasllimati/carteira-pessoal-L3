import { describe, expect, it } from "vitest";

import { weekMoney, weekMonths } from "./weekly";

const spent = (day: string, expense: string, income = "0.00") => ({ day, income, expense });
const usual = ["2026-12-20", "2026-12-13", "2026-12-06", "2026-11-29"].map((day) =>
  spent(day, "100.00"),
);

describe("dinheiro da semana", () => {
  it("soma os últimos 7 dias e compara com as quatro semanas anteriores", () => {
    const days = [...usual, spent("2026-12-21", "30.00", "5.00"), spent("2026-12-27", "20.00")];
    expect(weekMoney(days, "2026-12-27")).toEqual({
      income: "5.00",
      expense: "50.00",
      usual: "100.00",
    });
  });

  it("sem gasto em alguma das semanas, não compara", () => {
    expect(weekMoney(usual.slice(1), "2026-12-27").usual).toBeNull();
  });

  it("lê todos os meses das cinco semanas", () => {
    expect(weekMonths("2026-12-27")).toEqual(["2026-11", "2026-12"]);
    expect(weekMonths("2026-03-02")).toEqual(["2026-01", "2026-02", "2026-03"]);
  });
});
