import { describe, expect, it } from "vitest";

import { arrivalText, goalArrival } from "./pace";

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

describe("goalArrival: bordas (revisão 2026-12-14, QA)", () => {
  // Ritmo de 100,00 por mês: base nov/2024, último fechado nov/2025.
  const steady = [nw("2024-11", "0.00"), nw("2025-11", "1200.00"), nw("2025-12", "1200.00")];

  it("600 meses ainda é previsão; 601, não", () => {
    expect(goalArrival(steady, "61200.00", "2025-12")?.month).toBe("2075-12");
    expect(goalArrival(steady, "61200.01", "2025-12")?.month).toBeNull();
  });

  it("série no negativo (dívida maior que o investido) também anda pelo ritmo", () => {
    const points = [
      nw("2024-11", "-2400.00"),
      nw("2025-11", "-1200.00"),
      nw("2025-12", "-1200.00"),
    ];
    expect(goalArrival(points, "0.00", "2025-12")).toEqual({
      perMonth: "100.00",
      months: 12,
      missing: "1200.00",
      month: "2026-12",
    });
  });

  it("ritmo negativo: sem previsão", () => {
    const points = [nw("2024-11", "1200.00"), nw("2025-11", "0.00"), nw("2025-12", "0.00")];
    expect(goalArrival(points, "500.00", "2025-12")?.month).toBeNull();
  });

  it("na virada do ano, dezembro é o último mês fechado e o ritmo cruza o ano", () => {
    const points = [nw("2025-12", "0.00"), nw("2026-12", "1200.00"), nw("2027-01", "1250.00")];
    expect(goalArrival(points, "1550.00", "2027-01")).toEqual({
      perMonth: "100.00",
      months: 12,
      missing: "300.00",
      month: "2027-04",
    });
  });
});

describe("arrivalText", () => {
  const arrival = { perMonth: "1000.00", months: 12, missing: "5000.00", month: "2026-05" };
  const text = (change: Partial<{ [K in keyof typeof arrival]: (typeof arrival)[K] | null }>) =>
    arrivalText({ ...arrival, ...change } as typeof arrival)?.replaceAll("\u00a0", " ");

  it("diz o ritmo e o mês em que a meta chega", () => {
    expect(text({})).toContain("cresceu R$ 1.000,00 por mês nos últimos 12 meses fechados");
    expect(text({})).toMatch(/chega em maio de 2026\.$/);
  });

  it("um mês só fica no singular", () => {
    expect(text({ months: 1 })).toContain("por mês no último mês fechado,");
  });

  it("sem crescimento não promete data, e além de 50 anos diz isso", () => {
    const still = "No ritmo atual, o patrimônio não está crescendo: a meta não tem data.";
    expect(text({ month: null, perMonth: "0.00" })).toBe(still);
    expect(text({ month: null, perMonth: "-10.00" })).toBe(still);
    expect(text({ month: null })).toMatch(/levaria mais de 50 anos\.$/);
  });

  it("já batida pelo custo explica a diferença para as cotações", () => {
    expect(text({ missing: "0.00" })).toContain("a meta já está batida");
    expect(text({ missing: "-1.00" })).toContain("a meta já está batida");
  });

  it("sem histórico, sem frase", () => {
    expect(arrivalText(null)).toBeNull();
  });
});
