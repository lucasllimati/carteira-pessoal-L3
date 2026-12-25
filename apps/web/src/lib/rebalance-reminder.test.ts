import { describe, expect, it } from "vitest";

import { portfolioAlerts } from "./alerts";
import type { ClassSlice, RebalanceReminder } from "./api";
import { offTarget, reminderInput, reviewDue } from "./rebalance-reminder";

const slice = (asset_class: string, weight_pct: string, target_pct: string | null) =>
  ({ currency: "BRL", asset_class, weight_pct, target_pct }) as ClassSlice;
const classes = [
  slice("acoes", "55.01", "50.00"),
  slice("fiis", "20.00", "30.00"),
  slice("renda_fixa", "15.00", "20.00"),
  slice("cripto", "9.99", null),
];
const reminder = (extra: Partial<RebalanceReminder>): RebalanceReminder => ({
  distance_points: null,
  every_months: null,
  reviewed_on: null,
  next_on: null,
  ...extra,
});

describe("offTarget", () => {
  it("aponta quem passa da distância, para cima ou para baixo, do mais longe ao mais perto", () => {
    const found = offTarget(classes, "BRL", "5");

    // Renda fixa está a exatos 5 pontos: ainda não passou.
    expect(found.map((c) => [c.assetClass, c.gap])).toEqual([
      ["fiis", "-10.00"],
      ["acoes", "5.01"],
    ]);
  });

  it("sem distância escolhida ou em outra moeda, nada", () => {
    expect(offTarget(classes, "BRL", null)).toEqual([]);
    expect(offTarget(classes, "USD", "1")).toEqual([]);
  });
});

describe("reviewDue", () => {
  it("vale no próprio dia", () => {
    expect(reviewDue(reminder({ next_on: "2026-12-25" }), "2026-12-25")).toBe(true);
    expect(reviewDue(reminder({ next_on: "2026-12-26" }), "2026-12-25")).toBe(false);
    expect(reviewDue(reminder({}), "2026-12-25")).toBe(false);
    expect(reviewDue(null, "2026-12-25")).toBe(false);
  });
});

describe("avisos da Visão geral", () => {
  it("conta as classes longe da meta e a revisão vencida", () => {
    const alerts = portfolioAlerts({
      positions: [],
      classes,
      currency: "BRL",
      reminder: reminder({ distance_points: "5", next_on: "2026-12-01" }),
      today: "2026-12-25",
    });

    expect(alerts).toContainEqual({ kind: "off_target", count: 2 });
    expect(alerts).toContainEqual({ kind: "rebalance_due", count: 1 });
  });
});

describe("reminderInput", () => {
  it("aceita vírgula e vazio", () => {
    expect(reminderInput({ points: "7,5", months: "6" })).toEqual({
      distance_points: "7.50",
      every_months: 6,
    });
    expect(reminderInput({ points: " ", months: "" })).toEqual({
      distance_points: null,
      every_months: null,
    });
  });

  it("recusa fora de 1 a 50", () => {
    for (const points of ["0,5", "51", "abc"])
      expect(reminderInput({ points, months: "" })).toMatch(/de 1 a 50/);
  });
});
