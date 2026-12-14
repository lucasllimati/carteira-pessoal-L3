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
  it("usa os 12 meses fechados e o que falta na mesma base da série", () => {
    const points = [
      nw("2024-11", "10000.00"),
      nw("2024-12", "12000.00"),
      nw("2025-11", "24000.00"),
      nw("2025-12", "24500.00"), // mês em curso: fora do ritmo, mas é o "hoje" da série
    ];
    // Último mês fechado: nov/2025; base 12 meses antes (nov/2024): +14.000,00 em 12 meses
    // = 1.166,67/mês.
    // Falta: 30.000,00 − 24.500,00 = 5.500,00 → 5 meses depois de dez/2025.
    expect(goalArrival(points, "30000.00", "2025-12")).toEqual({
      perMonth: "1166.67",
      months: 12,
      missing: "5500.00",
      month: "2026-05",
    });
  });

  it("o mês em curso não entra no ritmo, mesmo com um salto nele", () => {
    const points = [nw("2025-10", "1000.00"), nw("2025-11", "2000.00"), nw("2025-12", "90000.00")];
    // Ritmo só de out→nov: 1.000,00/mês; falta 100.000,00 − 90.000,00 = 10.000,00 → 10 meses.
    expect(goalArrival(points, "100000.00", "2025-12")).toEqual({
      perMonth: "1000.00",
      months: 1,
      missing: "10000.00",
      month: "2026-10",
    });
  });

  it("já chegou pela série: chega neste mês", () => {
    const points = [nw("2025-10", "1000.00"), nw("2025-11", "2000.00"), nw("2025-12", "5000.00")];
    expect(goalArrival(points, "4000.00", "2025-12")?.month).toBe("2025-12");
  });

  it("sem crescimento, sem previsão; muito longe, também não", () => {
    expect(
      goalArrival([nw("2024-11", "100.00"), nw("2025-11", "100.00")], "150.00", "2025-12"),
    ).toEqual({ perMonth: "0.00", months: 12, missing: "50.00", month: null });
    expect(
      goalArrival([nw("2024-11", "0.00"), nw("2025-11", "12.00")], "1000000.00", "2025-12"),
    ).toEqual({ perMonth: "1.00", months: 12, missing: "999988.00", month: null });
  });

  it("com menos de dois meses fechados, nada", () => {
    expect(goalArrival([nw("2025-12", "100.00")], "500.00", "2025-12")).toBeNull();
    expect(
      goalArrival([nw("2025-11", "100.00"), nw("2025-12", "200.00")], "500.00", "2025-12"),
    ).toBeNull();
  });
});
