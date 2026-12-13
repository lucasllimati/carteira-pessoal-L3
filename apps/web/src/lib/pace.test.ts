import { describe, expect, it } from "vitest";

import { averageNewMoney, goalArrival } from "./pace";

const point = (date: string, contributed: string) => ({ date, contributed });

describe("averageNewMoney", () => {
  it("divide o dinheiro novo dos últimos 12 meses por 12", () => {
    const points = [
      point("2025-06-30", "1000.00"),
      point("2025-12-12", "2000.00"),
      point("2026-06-30", "5000.00"),
      point("2026-12-11", "8000.00"),
    ];
    // Base: o último ponto até 13/12/2025 (2.000,00); 6.000,00 em 12 meses.
    expect(averageNewMoney(points, "2026-12-13")).toEqual({ perMonth: "500.00", months: 12 });
  });

  it("com menos de um ano, usa os meses desde o começo", () => {
    const points = [point("2026-06-10", "600.00"), point("2026-12-10", "3600.00")];
    // Do zero em 10/06 até 13/12: 6 meses.
    expect(averageNewMoney(points, "2026-12-13")).toEqual({ perMonth: "600.00", months: 6 });
  });

  it("sem histórico, sem um mês inteiro ou com saída de dinheiro, não sugere", () => {
    expect(averageNewMoney([], "2026-12-13")).toBeNull();
    expect(averageNewMoney([point("2026-12-01", "100.00")], "2026-12-13")).toBeNull();
    expect(
      averageNewMoney(
        [point("2025-01-10", "5000.00"), point("2026-12-10", "4000.00")],
        "2026-12-13",
      ),
    ).toBeNull();
  });
});

const nw = (month: string, total: string) => ({ month, total });

describe("goalArrival", () => {
  it("no ritmo dos últimos 12 meses, diz o mês em que chega", () => {
    const points = [
      nw("2025-11", "10000.00"),
      nw("2025-12", "12000.00"),
      nw("2026-12", "24000.00"),
    ];
    // +12.000,00 em 12 meses = 1.000,00/mês; faltam 5.500,00 → 6 meses depois de dez/2026.
    expect(goalArrival(points, "5500.00", "2026-12")).toEqual({
      perMonth: "1000.00",
      months: 12,
      month: "2027-06",
    });
  });

  it("sem crescimento, sem previsão; muito longe, também não", () => {
    expect(
      goalArrival([nw("2025-12", "100.00"), nw("2026-12", "100.00")], "50.00", "2026-12"),
    ).toEqual({
      perMonth: "0.00",
      months: 12,
      month: null,
    });
    expect(
      goalArrival([nw("2025-12", "0.00"), nw("2026-12", "12.00")], "1000000.00", "2026-12"),
    ).toEqual({ perMonth: "1.00", months: 12, month: null });
    expect(goalArrival([nw("2026-12", "100.00")], "50.00", "2026-12")).toBeNull();
  });
});
