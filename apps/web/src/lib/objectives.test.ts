import { describe, expect, it } from "vitest";

import type { Objective } from "./api";
import { addSaved, objectivePace, objectiveView, sharedAccounts } from "./objectives";

const objective = (extra: Partial<Objective> = {}): Objective => ({
  id: "o1",
  name: "Viagem",
  target: "8000.00",
  saved: "2000.00",
  target_month: "2027-06",
  account_id: null,
  holding_id: null,
  follows: null,
  ticker: null,
  category_id: null,
  box: null,
  ...extra,
});
const accounts = [{ id: "a1", name: "Caixinha", balance: "5000.00" }];

describe("objectiveView", () => {
  it("usa o valor guardado e diz quanto falta por mês até o prazo", () => {
    const view = objectiveView(objective(), accounts, "2026-12-05");

    expect([view.current, view.missing, view.months, view.perMonth]).toEqual([
      "2000.00",
      "6000.00",
      6,
      "1000.00",
    ]);
    expect(view.account).toBeNull();
  });

  it("com conta ligada, vale o saldo dela", () => {
    const view = objectiveView(objective({ account_id: "a1" }), accounts, "2026-12-05");

    expect([view.current, view.account]).toEqual(["5000.00", "Caixinha"]);
  });

  it("conta ligada ainda não carregada não inventa progresso", () => {
    const box = objective({ holding_id: "h1", box: "Viagem", saved: "700.00" });
    expect(objectiveView(box, accounts, "2026-12-05")).toMatchObject({
      account: "Viagem",
      current: "700.00",
      unknown: false,
    });
    const view = objectiveView(objective({ account_id: "zz" }), accounts, "2026-12-05");

    expect(view.unknown).toBe(true);
  });
});

describe("sharedAccounts", () => {
  it("aponta a conta usada por mais de um objetivo", () => {
    const list = [
      objective({ id: "1", account_id: "a1" }),
      objective({ id: "2", account_id: "a1" }),
      objective({ id: "3", account_id: "a2" }),
      objective({ id: "4" }),
      objective({ id: "5" }),
    ];

    expect([...sharedAccounts(list)]).toEqual(["a1"]);
  });
});

describe("addSaved", () => {
  it("soma em centavos e recusa valor inválido, zero ou negativo", () => {
    expect(addSaved("100.10", "50,20")).toBe("150.30");
    expect(addSaved("0.00", "1.000,50")).toBe("1000.50");
    expect(addSaved("10.00", "")).toBeNull();
    expect(addSaved("10.00", "0")).toBeNull();
    expect(addSaved("10.00", "-5")).toBeNull();
    expect(addSaved("10.00", "abc")).toBeNull();
  });
});

describe("metas que seguem um número do app", () => {
  const followed = {
    current: "3000.00",
    perMonth: "500.00",
    window: 12,
    limit: false,
    source: "",
  };
  const asset = objective({ follows: "asset", ticker: "ITSA4", saved: "0.00" });

  it("sem o número, não inventa progresso", () => {
    expect(objectiveView(asset, [], "2026-12-05").unknown).toBe(true);
    expect(objectiveView(asset, [], "2026-12-05", { ...followed, current: null }).unknown).toBe(
      true,
    );
    expect(objectiveView(asset, [], "2026-12-05", followed)).toMatchObject({
      current: "3000.00",
      unknown: false,
    });
  });

  it("diz quanto falta e o mês em que chega", () => {
    expect(objectivePace(asset, followed, "2026-12")).toMatchObject({
      missing: "5000.00",
      month: "2027-10",
      reached: false,
    });
    expect(objectivePace(asset, null, "2026-12")).toBeNull();
  });

  it("no gasto, chega quem desce até o limite", () => {
    const spending = objective({ follows: "spending", target: "600.00" });
    const now = { ...followed, current: "800.00", perMonth: "50.00", limit: true };
    expect(objectivePace(spending, now, "2026-12")).toMatchObject({
      missing: "200.00",
      month: "2027-04",
    });
    expect(objectivePace(spending, { ...now, current: "500.00" }, "2026-12")?.reached).toBe(true);
    expect(objectivePace(spending, { ...now, perMonth: "-5.00" }, "2026-12")?.month).toBeNull();
  });
});
